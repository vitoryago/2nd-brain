import AVFoundation
import Foundation

/// Command line self-tests shipped inside the app binary so the voice pipeline can be verified
/// without clicking the interface:
///   Skydive --selftest-wav <pcm24k-mono.wav> [--engine]
///   Skydive --selftest-mic <seconds> [--engine]
enum SelfTest {
    static func run() -> Never {
        let args = CommandLine.arguments
        var ok = false
        if let index = args.firstIndex(of: "--selftest-wav"), index + 1 < args.count {
            let send = args.contains("--engine")
            ok = runWav(path: args[index + 1], sendToEngine: send, early: args.contains("--early"))
        } else if let index = args.firstIndex(of: "--selftest-mic"), index + 1 < args.count {
            let seconds = Double(args[index + 1]) ?? 5.0
            let send = args.contains("--engine")
            ok = runMic(seconds: seconds, sendToEngine: send)
        } else if let index = args.firstIndex(of: "--selftest-sim"), index + 1 < args.count {
            ok = runSimulated(paths: args[index + 1].split(separator: ",").map(String.init))
        } else {
            print("Uso: Skydive --selftest-wav <arquivo.wav> [--engine] | --selftest-mic <segundos> [--engine]")
        }
        exit(ok ? 0 : 1)
    }

    // MARK: WAV (no microphone needed)

    private static func runWav(path: String, sendToEngine: Bool, early: Bool = false) -> Bool {
        guard let key = LocalConfig.openAIKey else {
            print("ERRO: nenhuma chave da OpenAI encontrada.")
            return false
        }
        let pcm: Data
        do {
            pcm = try WavReader.pcm24kMono(from: URL(fileURLWithPath: path))
        } catch {
            print("ERRO: \(error.localizedDescription)")
            return false
        }
        let box = Box()
        let stream = AsyncStream<RealtimeTranscriber.Event> { continuation in
            box.continuation = continuation
            let transcriber = RealtimeTranscriber(apiKey: key, model: LocalConfig.transcriptionModel, prompt: LocalConfig.transcriptionPrompt)
            box.transcriber = transcriber
            transcriber.onEvent = { event in
                if case .partial(let text) = event {
                    if box.firstPartial == nil { box.firstPartial = Date() }
                    if box.verbose { print(String(format: "  parcial +%.0f ms: %@", Date().timeIntervalSince(box.startedAt) * 1000, text)) }
                }
                continuation.yield(event)
            }
        }
        let model = LocalConfig.transcriptionModel
        Task {
            let started = Date()
            box.startedAt = started
            print(String(format: "[transcrição] modelo %@ · arquivo %.1f s de áudio", model, Double(pcm.count) / 2.0 / 24000.0))
            let sendAudio: @Sendable () -> Void = {
                let chunk = 4800 // 100 ms de PCM16 a 24 kHz
                var offset = 0
                while offset < pcm.count {
                    let end = min(pcm.count, offset + chunk)
                    let piece = pcm.subdata(in: offset..<end)
                    box.transcriber?.sendAudio(piece)
                    offset = end
                    Thread.sleep(forTimeInterval: 0.1)
                }
                Thread.sleep(forTimeInterval: 0.06)
                box.commitAt = Date()
                box.transcriber?.commit()
            }
            box.transcriber?.connect()
            var audioTask: Task<Void, Never>?
            if early {
                audioTask = Task.detached {
                    try? await Task.sleep(nanoseconds: 80_000_000)
                    sendAudio()
                }
            }
            for await event in stream {
                switch event {
                case .ready:
                    print(String(format: "[transcrição] sessão pronta em %.0f ms", Date().timeIntervalSince(started) * 1000))
                    if !early {
                        audioTask = Task.detached(operation: sendAudio)
                    }
                case .partial:
                    break
                case .final(let text):
                    audioTask?.cancel()
                    let now = Date()
                    let afterCommit = box.commitAt.map { now.timeIntervalSince($0) * 1000 } ?? -1
                    print(String(format: "[transcrição] final em %.0f ms após o fim da fala (%.0f ms desde o início)", afterCommit, now.timeIntervalSince(started) * 1000))
                    print("TRANSCRICAO: \(text)")
                    if sendToEngine {
                        let engineOK = await Self.sendToEngine(task: text)
                        box.finish(ok: engineOK)
                    } else {
                        box.finish(ok: true)
                    }
                case .failed(let message):
                    audioTask?.cancel()
                    print("ERRO: \(message)")
                    box.finish(ok: false)
                }
            }
        }
        return runLoop(until: box, timeout: 45)
    }

    // MARK: Real microphone (asks macOS for permission)

    private static func runMic(seconds: Double, sendToEngine: Bool) -> Bool {
        guard let key = LocalConfig.openAIKey else {
            print("ERRO: nenhuma chave da OpenAI encontrada.")
            return false
        }
        let box = Box()
        box.verbose = true
        let listener = VoiceListener(apiKey: key, model: LocalConfig.transcriptionModel, prompt: LocalConfig.transcriptionPrompt, holdAtStart: true)
        box.listener = listener
        let stream = AsyncStream<String> { continuation in
            box.textContinuation = continuation
            listener.onPartial = { text in print("  parcial: \(text)") }
            listener.onReady = { print(String(format: "  [sessão de transcrição pronta em %.0f ms]", Date().timeIntervalSince(box.startedAt) * 1000)) }
            listener.onLevel = { level in if level > box.maxLevel { box.maxLevel = level } }
            listener.onSpeechEnd = { print("[transcrição] fala encerrada, aguardando o texto final…") }
            listener.onFailure = { message in print("ERRO: \(message)"); continuation.finish() }
            listener.onFinal = { text, latency in
                print(String(format: "[transcrição] final em %.0f ms após o fim da fala", latency))
                print("TRANSCRICAO: \(text)")
                continuation.yield(text)
                continuation.finish()
            }
        }
        let permission = DispatchSemaphore(value: 0)
        var allowed = false
        AVCaptureDevice.requestAccess(for: .audio) { granted in
            allowed = granted
            permission.signal()
        }
        Task {
            let started = Date()
            print(String(format: "[microfone] falando por %.1f s (segure e fale algo em português)…", seconds))
            permission.wait()
            guard allowed else {
                print("ERRO: permissão de microfone negada. Autorize o Skydive em Ajustes do Sistema > Privacidade e Segurança > Microfone.")
                box.finish(ok: false)
                return
            }
            box.startedAt = Date()
            listener.start()
            try? await Task.sleep(nanoseconds: UInt64(seconds * 1_000_000_000))
            listener.endHold()
            var text: String?
            for await value in stream { text = value }
            listener.stop()
            print(String(format: "[microfone] nível máximo ouvido: %.2f", box.maxLevel))
            if let text {
                print(String(format: "[microfone] total %.0f ms", Date().timeIntervalSince(started) * 1000))
                if sendToEngine {
                    let ok = await Self.sendToEngine(task: text)
                    box.finish(ok: ok)
                } else {
                    box.finish(ok: true)
                }
            } else {
                box.finish(ok: false)
            }
        }
        return runLoop(until: box, timeout: 75)
    }

    // MARK: Simulated auto-listening (feeds WAVs through the real VoiceListener + OpenAI session)

    private static func runSimulated(paths: [String]) -> Bool {
        guard let key = LocalConfig.openAIKey else {
            print("ERRO: nenhuma chave da OpenAI encontrada.")
            return false
        }
        let clips: [(String, Data)] = paths.compactMap { path in
            guard let data = try? WavReader.pcm24kMono(from: URL(fileURLWithPath: path)) else { return nil }
            return (URL(fileURLWithPath: path).lastPathComponent, data)
        }
        guard !clips.isEmpty else { print("ERRO: nenhum WAV válido."); return false }
        let box = Box()
        box.verbose = true
        let started = Date()
        box.startedAt = started
        let listener = VoiceListener(apiKey: key, model: LocalConfig.transcriptionModel, prompt: LocalConfig.transcriptionPrompt, holdAtStart: false, simulated: true)
        box.listener = listener
        listener.onReady = {
            if box.readyAt == nil { box.readyAt = Date() }
        }
        listener.onPartial = { text in
            if box.verbose { print(String(format: "  parcial +%.0f ms: %@", Date().timeIntervalSince(started) * 1000, text)) }
        }
        listener.onSpeechEnd = { print(String(format: "[auto] fim da fala detectado +%.0f ms", Date().timeIntervalSince(started) * 1000)) }
        listener.onFinal = { text, latency in
            box.recordFinal(text: text, latency: latency)
            // Emulate the app: after handling a reply it resumes the same paused session.
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.08) { listener.resumeCapture() }
        }
        listener.onFailure = { message in
            box.recordFailure(message)
        }
        listener.start()
        Task {
            // Wait for the transcription session (first connection only).
            var waited = 0.0
            while box.readyAt == nil && box.failureMessage == nil && box.finals.count == 0 && waited < 10 {
                try? await Task.sleep(nanoseconds: 50_000_000); waited += 0.05
            }
            if let failure = box.failureMessage { print("ERRO: \(failure)"); box.finish(ok: false); return }
            if let readyAt = box.readyAt { print(String(format: "[auto] sessão pronta em %.0f ms (só uma vez; depois é reaproveitada)", readyAt.timeIntervalSince(started) * 1000)) }
            for (index, clip) in clips.enumerated() {
                let name = clip.0
                let pcm = clip.1
                let expected = box.finals.count + 1
                let begin = Date()
                let chunk = 2048 // ~42.7 ms
                var offset = 0
                while offset < pcm.count {
                    let end = min(pcm.count, offset + chunk)
                    let piece = pcm.subdata(in: offset..<end)
                    listener.feedForTesting(piece, level: Simulator.level(piece))
                    offset = end
                    try? await Task.sleep(nanoseconds: 42_700_000)
                }
                // Feed silence until the VAD closes the utterance (or 2 s max).
                var silence = 0
                while box.finals.count < expected && silence < 50 && box.failureMessage == nil {
                    listener.feedForTesting(Data(count: 4096), level: 0)
                    silence += 1
                    try? await Task.sleep(nanoseconds: 42_700_000)
                }
                if box.finals.count >= expected {
                    let entry = box.finals[expected - 1]
                    print(String(format: "[auto] %@ → final %.0f ms após o início do arquivo (%.0f ms após o commit) | %@", name, Date().timeIntervalSince(begin) * 1000, entry.latency, entry.text))
                } else if let failure = box.failureMessage {
                    print("ERRO: \(failure)")
                } else {
                    print("[auto] \(name) → sem texto final")
                }
                _ = index
            }
            listener.stop()
            let ok = box.failureMessage == nil && box.finals.count == clips.count && box.finals.allSatisfy { !$0.text.isEmpty }
            box.finish(ok: ok)
        }
        return runLoop(until: box, timeout: 60)
    }

    private enum Simulator {
        static func level(_ pcm: Data) -> Float {
            var sum: Double = 0
            let count = pcm.count / 2
            guard count > 0 else { return 0 }
            pcm.withUnsafeBytes { raw in
                let samples = raw.bindMemory(to: Int16.self)
                for index in 0..<count {
                    let value = Double(samples[index]) / 32768.0
                    sum += value * value
                }
            }
            return Float((sum / Double(count)).squareRoot())
        }
    }

    // MARK: engine

    private static func sendToEngine(task: String) async -> Bool {
        let client = EngineClient(baseURL: LocalConfig.engineURL)
        do {
            let status = try await client.status()
            print("[motor] provedor=\(status.provider ?? "?") modelo=\(status.model ?? "?")")
            let started = Date()
            let first = try await client.submit(task: task, mode: "live")
            var snapshot = first
            var processed = 0
            while true {
                let events = snapshot.events ?? []
                if processed < events.count {
                    for event in events[processed...] {
                        if event.type == "action" {
                            print("[ação] \(event.detail ?? event.message ?? "")")
                        }
                    }
                    processed = events.count
                }
                if snapshot.status == "waiting_confirmation" {
                    // Self-test never approves risky actions by itself.
                    print("[motor] aguardando confirmação humana: \(snapshot.pending_reason ?? "")")
                    print("STATUS: waiting_confirmation")
                    return false
                }
                if ["done", "error", "cancelled", "stopped", "needs_user", "paused_takeover", "needs_confirmation", "max_steps"].contains(snapshot.status) {
                    break
                }
                try? await Task.sleep(nanoseconds: 180_000_000)
                snapshot = try await client.task(id: first.id)
            }
            let elapsed = Date().timeIntervalSince(started) * 1000
            print(String(format: "[motor] status=%@ em %.0f ms", snapshot.status, elapsed))
            if let say = snapshot.say, !say.isEmpty { print("RESPOSTA: \(say)") }
            if let error = snapshot.error, !error.isEmpty { print("ERRO DO MOTOR: \(error)") }
            return snapshot.status == "done"
        } catch {
            print("ERRO DO MOTOR: \(error.localizedDescription)")
            return false
        }
    }

    // MARK: helpers

    private final class Box: @unchecked Sendable {
        var verbose = false
        var maxLevel: Float = 0
        var startedAt = Date()
        var firstPartial: Date?
        var commitAt: Date?
        var continuation: AsyncStream<RealtimeTranscriber.Event>.Continuation?
        var textContinuation: AsyncStream<String>.Continuation?
        var transcriber: RealtimeTranscriber?
        var listener: VoiceListener?
        var readyAt: Date?
        var failureMessage: String?
        var finals: [(text: String, latency: Double)] = []
        private let lock = NSLock()
        private var done = false
        private var result = false

        func recordFinal(text: String, latency: Double) {
            lock.lock(); finals.append((text, latency)); lock.unlock()
        }

        func recordFailure(_ message: String) {
            lock.lock(); failureMessage = message; lock.unlock()
        }

        func finish(ok: Bool) {
            lock.lock()
            if done { lock.unlock(); return }
            done = true
            result = ok
            lock.unlock()
            CFRunLoopStop(CFRunLoopGetMain())
        }

        func runLoopResult() -> Bool {
            lock.lock(); defer { lock.unlock() }
            return done && result
        }
    }

    private static func runLoop(until box: Box, timeout: TimeInterval) -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if CFRunLoopRunInMode(.defaultMode, 0.1, false) == .stopped { break }
        }
        return box.runLoopResult()
    }
}
