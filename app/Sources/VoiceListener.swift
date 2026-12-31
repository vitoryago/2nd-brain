import AVFoundation
import Foundation

/// Turns microphone audio into utterances while keeping ONE realtime transcription session open.
///
/// - In automatic mode it waits for speech (simple loudness VAD), keeps ~280 ms of pre-roll and
///   streams the utterance; after a short silence it commits. The final transcript arrives while
///   the WebSocket stays open for the next utterance.
/// - `pauseCapture()` discards audio while Skydive thinks, acts or speaks (so it never hears
///   itself); `resumeCapture()` makes it listen again immediately, with no new handshake.
/// - `beginHold()`/`endHold()` provide push-to-talk for the microphone button and the global
///   shortcut, even when automatic listening is paused.
///
/// All mutable state lives on the AudioCapture queue. Events reach the UI on the main queue.
final class VoiceListener {
    var onLevel: ((Float) -> Void)?
    var onPartial: ((String) -> Void)?
    var onSpeechEnd: (() -> Void)?
    var onFinal: ((String, Double) -> Void)?
    var onFailure: ((String) -> Void)?
    var onReady: (() -> Void)?
    var onShortTap: (() -> Void)?

    private enum State { case idle, speech, hold, ending, paused }

    private let capture = AudioCapture()
    private let apiKey: String
    private let model: String
    private let prompt: String
    private let holdAtStart: Bool
    private let simulated: Bool

    private var transcriber: RealtimeTranscriber?
    private var active = false
    private var ready = false
    private var state: State = .idle
    private var holdActive = false
    private var discardNextFinal = false
    private var generation = 0
    private var ring: [Data] = []
    private var bufferedMs = 0.0
    private var loudStreak = 0
    private var lastLoudAt = Date.distantPast
    private var noiseFloor: Float = 0.004
    private var commitAt: Date?
    private var idleFailures = 0
    private var lastLevelNotify = Date.distantPast
    private var lastDisplayedLevel: Float = 0

    private let maxUtteranceMs = 25_000.0
    private let preRollChunks = 6
    private var endSilence: TimeInterval {
        if let raw = ProcessInfo.processInfo.environment["SKYDIVE_VAD_SILENCE_MS"], let value = Double(raw), value >= 250, value <= 1500 {
            return value / 1000.0
        }
        return 0.46
    }

    init(apiKey: String, model: String, prompt: String, holdAtStart: Bool = false, simulated: Bool = false) {
        self.apiKey = apiKey
        self.model = model
        self.prompt = prompt
        self.holdAtStart = holdAtStart
        self.simulated = simulated
    }

    /// Feeds PCM16/24 kHz buffers as if they came from the microphone (used by the self-test).
    func feedForTesting(_ pcm: Data, level: Float) {
        capture.queue.async { [weak self] in self?.handleChunk(pcm, level) }
    }

    // MARK: public API (any thread)

    func start() {
        capture.onChunk = { [weak self] data, level in self?.handleChunk(data, level) }
        let alreadyRunning = capture.isRunning
        capture.sync { [weak self] in
            guard let self, !self.active else { return }
            self.active = true
            self.noiseFloor = 0.004
            self.idleFailures = 0
            self.discardNextFinal = false
            self.holdActive = self.holdAtStart
            self.state = self.holdAtStart ? .hold : .idle
            self.resetBuffers()
            self.openTranscriber()
        }
        if !simulated && !alreadyRunning {
            do { try capture.start() } catch {
                capture.sync { [weak self] in
                    self?.active = false
                    self?.closeTranscriber()
                }
                let message = error.localizedDescription
                DispatchQueue.main.async { [weak self] in self?.onFailure?(message) }
            }
        }
    }

    /// Stops the microphone and closes the session for good.
    func stop() {
        capture.sync { [weak self] in
            guard let self else { return }
            self.active = false
            self.state = .idle
            self.holdActive = false
            self.discardNextFinal = false
            self.generation &+= 1
            self.closeTranscriber()
            self.resetBuffers()
            self.notifyLevel(0, force: true)
        }
        if !simulated { capture.stop() }
    }

    /// Keeps the connection and the microphone warm but ignores all audio until `resumeCapture()`.
    func pauseCapture() {
        capture.sync { [weak self] in
            guard let self, self.active else { return }
            self.holdActive = false
            if self.state == .ending { return } // a final transcript is on its way; let it finish
            let uncommitted = (self.state == .speech || self.state == .hold) && self.bufferedMs > 0
            if uncommitted { self.transcriber?.clear() }
            self.state = .paused
            self.discardNextFinal = false
            self.resetBuffers()
            self.notifyLevel(0, force: true)
        }
    }

    /// Listens again immediately. Does nothing if the previous utterance is still waiting for its final.
    func resumeCapture() {
        capture.sync { [weak self] in
            guard let self, self.active else { return }
            guard self.state == .paused || self.state == .ending else { return }
            if self.state == .ending { return }
            self.discardNextFinal = false
            self.holdActive = false
            self.state = .idle
            self.resetBuffers()
            if self.transcriber == nil { self.openTranscriber() }
        }
    }

    /// Push-to-talk begins, even when automatic listening is paused.
    func beginHold() {
        capture.sync { [weak self] in
            guard let self, self.active, self.state != .ending else { return }
            self.discardNextFinal = false
            self.holdActive = true
            if self.state == .idle || self.state == .paused {
                self.state = .hold
                self.resetBuffers()
            }
        }
    }

    /// Push-to-talk ends: commit right away, or silently discard a too-short tap.
    func endHold() {
        capture.sync { [weak self] in
            guard let self, self.active, self.holdActive else { return }
            self.holdActive = false
            guard self.state == .hold || self.state == .speech else { return }
            if self.bufferedMs < 280 {
                // Commit so the server clears its uncommitted buffer, but throw the result away.
                self.discardNextFinal = true
                self.state = .ending
                self.commitAt = nil
                self.transcriber?.commit()
            } else {
                self.commitNow()
            }
        }
    }

    // MARK: audio thread (capture.queue)

    private func handleChunk(_ pcm: Data, _ level: Float) {
        guard active else { return }
        if state == .paused { return }
        notifyLevel(level)
        guard state != .ending else { return }
        let now = Date()
        let durationMs = Double(pcm.count / 2) / 24.0

        if state == .idle && !holdActive {
            if level < 0.02 {
                noiseFloor = noiseFloor * 0.93 + min(level, 0.012) * 0.07
            }
        }
        let threshold = max(0.010, min(0.05, noiseFloor * 2.8))

        if holdActive {
            if state == .idle || state == .paused {
                state = .hold
                resetBuffers()
            }
            send(pcm)
            bufferedMs += durationMs
            if bufferedMs >= 30_000 { commitNow() }
            return
        }

        switch state {
        case .idle:
            ring.append(pcm)
            if ring.count > preRollChunks { ring.removeFirst() }
            if level > threshold { loudStreak += 1 } else { loudStreak = 0 }
            if loudStreak >= 3 {
                state = .speech
                lastLoudAt = now
                bufferedMs = 0
                let prelude = ring
                ring.removeAll()
                loudStreak = 0
                for chunk in prelude {
                    send(chunk)
                    bufferedMs += Double(chunk.count / 2) / 24.0
                }
            }
        case .speech:
            send(pcm)
            bufferedMs += durationMs
            if level > threshold * 0.8 { lastLoudAt = now }
            if bufferedMs >= maxUtteranceMs {
                commitNow()
            } else if bufferedMs > 340 && now.timeIntervalSince(lastLoudAt) > endSilence {
                commitNow()
            }
        case .hold:
            send(pcm)
            bufferedMs += durationMs
            if bufferedMs >= 30_000 { commitNow() }
        case .ending, .paused:
            break
        }
    }

    private func commitNow() {
        guard state == .speech || state == .hold else { return }
        state = .ending
        commitAt = Date()
        discardNextFinal = false
        transcriber?.commit()
        let listener = self
        DispatchQueue.main.async { listener.onSpeechEnd?() }
    }

    private func send(_ pcm: Data) {
        transcriber?.sendAudio(pcm)
    }

    private func resetBuffers() {
        ring.removeAll()
        bufferedMs = 0
        loudStreak = 0
        commitAt = nil
    }

    // MARK: transcriber

    private func openTranscriber() {
        generation &+= 1
        let current = generation
        let client = RealtimeTranscriber(apiKey: apiKey, model: model, prompt: prompt)
        client.onEvent = { [weak self] event in
            guard let self else { return }
            self.capture.sync { self.handle(event, from: current) }
        }
        transcriber = client
        ready = false
        client.connect()
    }

    private func closeTranscriber() {
        transcriber?.close()
        transcriber = nil
        ready = false
    }

    private func handle(_ event: RealtimeTranscriber.Event, from id: Int) {
        guard active, id == generation else { return }
        switch event {
        case .ready:
            ready = true
            idleFailures = 0
            notifyUI { $0.onReady?() }
        case .partial(let text):
            if state == .speech || state == .hold {
                notifyUI { $0.onPartial?(text) }
            }
        case .final(let text):
            guard state == .ending else { return } // stale result from a discarded utterance
            let latency = commitAt.map { Date().timeIntervalSince($0) * 1000.0 } ?? 0.0
            let discard = discardNextFinal
            discardNextFinal = false
            resetBuffers()
            if discard {
                state = .idle
                notifyUI { $0.onShortTap?() }
            } else {
                // Stay paused until the app finishes thinking/acting/speaking and calls resumeCapture().
                state = .paused
                notifyUI { $0.onFinal?(text, latency) }
            }
        case .failed(let message):
            if (state == .idle || state == .paused) && idleFailures < 2 {
                // The idle connection expired or dropped: reconnect quietly, nothing was lost.
                idleFailures += 1
                closeTranscriber()
                openTranscriber()
                return
            }
            state = .paused
            notifyUI { $0.onFailure?(message) }
        }
    }

    // MARK: notifications

    private func notifyUI(_ block: @escaping (VoiceListener) -> Void) {
        DispatchQueue.main.async { [weak self] in
            guard let self else { return }
            block(self)
        }
    }

    private func notifyLevel(_ level: Float, force: Bool = false) {
        let now = Date()
        let displayed = min(1.0, max(0.0, level * 11.0))
        if force {
            lastLevelNotify = now
            lastDisplayedLevel = displayed
            notifyUI { $0.onLevel?(displayed) }
            return
        }
        // Silence (or very low room noise) never needs a UI update: the view can rest at zero
        // instead of redrawing many times a second while the person is not speaking.
        if displayed < 0.10 {
            if lastDisplayedLevel > 0 {
                lastDisplayedLevel = 0
                notifyUI { $0.onLevel?(0) }
            }
            return
        }
        if now.timeIntervalSince(lastLevelNotify) < 0.07 { return }
        lastLevelNotify = now
        lastDisplayedLevel = displayed
        notifyUI { $0.onLevel?(displayed) }
    }
}
