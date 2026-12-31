import Foundation

/// Streaming speech-to-text through OpenAI's realtime transcription endpoint.
///
/// Uses `gpt-live-transcribe`: partial words arrive while the person speaks. That model has no
/// server-side turn detection, so the app commits each utterance itself. The WebSocket is kept
/// open between utterances (one connection per listening period), which removes the handshake
/// from every spoken command. Audio is raw PCM16 little-endian, mono, 24 kHz, base64 in JSON.
final class RealtimeTranscriber {
    enum Event {
        case ready
        case partial(String)
        case final(String)
        case failed(String)
    }

    var onEvent: ((Event) -> Void)?

    private let apiKey: String
    private let model: String
    private let language: String
    private let prompt: String
    private let session: URLSession
    private var task: URLSessionWebSocketTask?

    private let queue = DispatchQueue(label: "com.skydive.transcriber")
    private var ready = false
    private var closed = false
    private var awaitingFinal = false
    private var commitRequested = false
    private var pending: [String] = []
    private var pendingBytes = 0
    private var currentText = ""
    private var everReady = false

    private static let maxPendingBytes = 24000 * 2 * 20 // at most 20 s waiting for the first session

    init(apiKey: String, model: String, language: String = "pt", prompt: String = "") {
        self.apiKey = apiKey
        self.model = model
        self.language = language
        self.prompt = prompt
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 30
        config.timeoutIntervalForResource = 3600
        self.session = URLSession(configuration: config)
    }

    // MARK: lifecycle

    func connect() {
        guard !apiKey.isEmpty else {
            closed = true
            emit(.failed("Nenhuma chave da OpenAI foi encontrada. Coloque a chave em ~/.config/skydive/openai_key ou na variável OPENAI_API_KEY."))
            return
        }
        guard !closed, let url = URL(string: "wss://api.openai.com/v1/realtime?intent=transcription") else { return }
        var request = URLRequest(url: url)
        request.setValue("Bearer \(apiKey)", forHTTPHeaderField: "Authorization")
        let socket = session.webSocketTask(with: request)
        queue.async {
            self.task = socket
        }
        socket.resume()
        queue.async { self.sendSessionUpdate() }
        receiveLoop(socket)
        queue.asyncAfter(deadline: .now() + 10) { [weak self] in
            guard let self, !self.ready, !self.closed else { return }
            self.fail("A transcrição demorou para responder. Confira a internet e tente de novo.")
        }
    }

    /// Queues raw PCM16 (24 kHz mono) for the current utterance. Ignored between utterances.
    func sendAudio(_ data: Data) {
        guard !data.isEmpty else { return }
        let encoded = data.base64EncodedString()
        queue.async {
            guard !self.closed, !self.awaitingFinal else { return }
            if self.ready {
                self.sendJSON(["type": "input_audio_buffer.append", "audio": encoded])
            } else if self.pendingBytes + data.count <= Self.maxPendingBytes {
                self.pending.append(encoded)
                self.pendingBytes += data.count
            }
        }
    }

    /// Ends the utterance. The server answers with a final transcript and the session stays open.
    func commit() {
        queue.async {
            guard !self.closed else { return }
            self.awaitingFinal = true
            self.commitRequested = true
            if self.ready { self.sendCommitIfNeeded() }
        }
    }

    /// Drops any uncommitted audio in the current utterance (cancel / barge-in).
    func clear() {
        queue.async {
            guard !self.closed else { return }
            if self.ready && !self.awaitingFinal {
                self.sendJSON(["type": "input_audio_buffer.clear"])
            }
            self.currentText = ""
            self.pending.removeAll()
            self.pendingBytes = 0
            self.commitRequested = false
        }
    }

    /// Ends the session for good. No event is emitted after this.
    func close() {
        queue.async {
            self.closed = true
            self.teardown()
        }
    }

    // MARK: internals (all called on `queue`)

    private func sendSessionUpdate() {
        let transcription: [String: Any] = [
            "model": model,
            "language": language,
            "prompt": prompt,
        ]
        let session: [String: Any] = [
            "type": "transcription",
            "audio": [
                "input": [
                    "format": ["type": "audio/pcm", "rate": 24000],
                    "transcription": transcription,
                ],
            ],
        ]
        sendJSON(["type": "session.update", "session": session])
    }

    private func flushPendingIfNeeded() {
        guard pending.count > 0 else { return }
        let queued = pending
        pending.removeAll()
        pendingBytes = 0
        for item in queued {
            sendJSON(["type": "input_audio_buffer.append", "audio": item])
        }
    }

    private func sendCommitIfNeeded() {
        guard ready, commitRequested else { return }
        commitRequested = false
        flushPendingIfNeeded()
        sendJSON(["type": "input_audio_buffer.commit"])
    }

    private func sendJSON(_ object: [String: Any]) {
        guard let task, let data = try? JSONSerialization.data(withJSONObject: object),
              let text = String(data: data, encoding: .utf8) else { return }
        task.send(.string(text)) { [weak self] error in
            if let error {
                self?.queue.async { self?.fail("A conexão com a transcrição caiu: \(error.localizedDescription)") }
            }
        }
    }

    private func receiveLoop(_ socket: URLSessionWebSocketTask) {
        Task { [weak self] in
            while true {
                do {
                    let message = try await socket.receive()
                    guard let self else { return }
                    switch message {
                    case .string(let text):
                        self.queue.async { self.handle(text) }
                    case .data(let data):
                        if let text = String(data: data, encoding: .utf8) {
                            self.queue.async { self.handle(text) }
                        }
                    @unknown default:
                        break
                    }
                } catch {
                    self?.queue.async {
                        guard let self, !self.closed else { return }
                        if self.everReady {
                            self.fail("A conexão com a transcrição caiu.")
                        } else {
                            self.fail("Não consegui abrir a transcrição. Confira a internet, a chave da OpenAI e tente de novo.")
                        }
                    }
                    return
                }
            }
        }
    }

    private func handle(_ text: String) {
        guard !closed, let data = text.data(using: .utf8),
              let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let type = object["type"] as? String else { return }
        switch type {
        case "session.updated":
            ready = true
            everReady = true
            flushPendingIfNeeded()
            sendCommitIfNeeded()
            emit(.ready)
        case "conversation.item.input_audio_transcription.delta":
            if let delta = object["delta"] as? String, !awaitingFinal {
                currentText += delta
                let shown = currentText.trimmedSpeech
                if !shown.isEmpty { emit(.partial(shown)) }
            }
        case "conversation.item.input_audio_transcription.completed":
            let transcript = (object["transcript"] as? String)
                ?? (object["content"] as? String)
                ?? (object["text"] as? String) ?? currentText
            let trimmed = transcript.trimmedSpeech
            currentText = ""
            awaitingFinal = false
            commitRequested = false
            emit(.final(trimmed))
        case "conversation.item.input_audio_transcription.failed", "error":
            var message = "A transcrição não conseguiu entender o áudio."
            if let err = object["error"] as? [String: Any], let detail = err["message"] as? String {
                message = detail
            }
            fail(message)
        default:
            break
        }
    }

    private func fail(_ message: String) {
        guard !closed else { return }
        closed = true
        emit(.failed(message))
        teardown()
    }

    private func teardown() {
        ready = false
        awaitingFinal = false
        commitRequested = false
        pending.removeAll()
        pendingBytes = 0
        currentText = ""
        task?.cancel(with: .normalClosure, reason: nil)
        task = nil
    }

    private func emit(_ event: Event) {
        DispatchQueue.main.async { [weak self] in self?.onEvent?(event) }
    }
}

// MARK: - Tiny WAV reader used by the self-test and by tests without a microphone

enum WavReader {
    static func pcm24kMono(from url: URL) throws -> Data {
        let raw = try Data(contentsOf: url)
        guard raw.count > 44, raw.prefix(4) == Data("RIFF".utf8), raw[8..<12] == Data("WAVE".utf8) else {
            throw EngineFailure.server("O arquivo não é um WAV válido.")
        }
        var offset = 12
        var channels = 1
        var rate = 24000
        var bits = 16
        var payload = Data()
        while offset + 8 <= raw.count {
            let id = raw[offset..<offset + 4]
            let size = Int(raw[offset + 4..<offset + 8].withUnsafeBytes { $0.load(as: UInt32.self) }.littleEndian)
            let start = offset + 8
            let end = min(raw.count, start + size)
            if id == Data("fmt ".utf8), size >= 16 {
                channels = Int(raw[start + 2..<start + 4].withUnsafeBytes { $0.load(as: UInt16.self) }.littleEndian)
                rate = Int(raw[start + 4..<start + 8].withUnsafeBytes { $0.load(as: UInt32.self) }.littleEndian)
                bits = Int(raw[start + 14..<start + 16].withUnsafeBytes { $0.load(as: UInt16.self) }.littleEndian)
            } else if id == Data("data".utf8) {
                payload = raw.subdata(in: start..<end)
            }
            offset = start + size + (size % 2)
        }
        guard channels == 1, rate == 24000, bits == 16, !payload.isEmpty else {
            throw EngineFailure.server("O WAV de teste precisa ser PCM de 16 bits, mono, 24000 Hz.")
        }
        return payload
    }
}
