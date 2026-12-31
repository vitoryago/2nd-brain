import AVFoundation
import AppKit
import Foundation
import SwiftUI

@MainActor
final class AppModel: ObservableObject {
    // MARK: Published state

    @Published var phase: Phase = .starting
    @Published var messages: [ChatMessage] = []
    @Published var liveTranscript: String = ""
    @Published var engineStatus: EngineStatus?
    @Published var engineMessage: String?
    @Published var audioLevel: Float = 0
    @Published var micMessage: String?
    @Published var confirmation: ConfirmationRequest?
    @Published var retryAvailable: Bool = false
    @Published var panelVisible: Bool = true
    @Published var isHolding: Bool = false
    @Published var lastTranscriptionMs: Double?
    @Published var typedText: String = ""
    @Published var showTypedField: Bool = false
    @Published var micAllowed: Bool = AVCaptureDevice.authorizationStatus(for: .audio) == .authorized

    @Published var autoListen: Bool {
        didSet {
            guard autoListen != oldValue else { return }
            defaults.set(autoListen, forKey: Keys.autoListen)
            if autoListen {
                micMessage = nil
                if phase == .idle { beginListeningIfPossible() }
            } else {
                resumeTask?.cancel()
                teardownListener()
                if phase == .listening || phase == .transcribing {
                    phase = .idle
                }
            }
        }
    }

    @Published var actLive: Bool {
        didSet { defaults.set(actLive, forKey: Keys.actLive) }
    }

    @Published var voiceReplies: Bool {
        didSet {
            defaults.set(voiceReplies, forKey: Keys.voiceReplies)
            if !voiceReplies && phase == .speaking {
                speech.stop()
                phase = .idle
                scheduleResume(after: 0.15)
            }
        }
    }

    // MARK: Types and constants

    private enum Keys {
        static let autoListen = "skydive.autoListen"
        static let actLive = "skydive.actLive"
        static let voiceReplies = "skydive.voiceReplies"
    }

    private struct Turn {
        let speaker: String
        let text: String
    }

    nonisolated static let micDeniedMessage = "Para eu ouvir, permita o microfone em Ajustes do Sistema > Privacidade e Segurança > Microfone e volte aqui."

    /// Context sent with each task is bounded: at most 8 recent turns (about 3400 characters) plus
    /// a compact summary of older turns, so a long conversation never grows the model prompt without limit.
    private let contextRecentTurns = 8
    private let contextPerTurnChars = 340
    private let contextMaxChars = 3400
    private let contextSummaryChars = 520

    // MARK: Private state

    let client: EngineClient
    let supervisor: EngineSupervisor
    let speech = SpeechSpeaker()
    private let defaults = UserDefaults.standard
    private var listener: VoiceListener?
    private var pollTask: Task<Void, Never>?
    private var resumeTask: Task<Void, Never>?
    private var connectTask: Task<Void, Never>?
    private var currentTaskID: String?
    private var lastSubmittedTask: String?
    private var lastRawTask: String?
    private var lastRawContext: String = ""
    private var seenEvents = 0
    private var started = false
    private var micGranted = AVCaptureDevice.authorizationStatus(for: .audio) == .authorized
    private var lastFailureLine: String?
    private var dialogue: [Turn] = []

    init() {
        self.client = EngineClient(baseURL: LocalConfig.engineURL)
        self.supervisor = EngineSupervisor()
        self.autoListen = defaults.object(forKey: Keys.autoListen) as? Bool ?? true
        self.actLive = defaults.object(forKey: Keys.actLive) as? Bool ?? true
        self.voiceReplies = defaults.object(forKey: Keys.voiceReplies) as? Bool ?? true
    }

    // MARK: Startup and engine

    func start() {
        guard !started else { return }
        started = true
        requestMicrophoneIfNeeded()
        connect()
    }

    func connect() {
        connectTask?.cancel()
        phase = .starting
        engineMessage = "Abrindo o motor do Skydive…"
        connectTask = Task { [weak self] in
            guard let self else { return }
            let result = await self.supervisor.ensureRunning(client: self.client)
            guard !Task.isCancelled else { return }
            switch result {
            case .success(let status):
                self.engineStatus = status
                self.engineMessage = nil
                self.phase = .idle
                self.requestMicrophoneIfNeeded()
                self.beginListeningIfPossible()
            case .failure(let failure):
                self.engineMessage = failure.errorDescription
                self.phase = .failed
            }
        }
    }

    // MARK: Microphone permission

    func requestMicrophoneIfNeeded() {
        let status = AVCaptureDevice.authorizationStatus(for: .audio)
        switch status {
        case .authorized:
            micGranted = true
            micAllowed = true
            micMessage = nil
        case .notDetermined:
            micAllowed = false
            resumeTask?.cancel()
            AVCaptureDevice.requestAccess(for: .audio) { [weak self] granted in
                DispatchQueue.main.async {
                    guard let self else { return }
                    self.micGranted = granted
                    self.micAllowed = granted
                    self.micMessage = granted ? nil : Self.micDeniedMessage
                    if granted, self.phase == .idle {
                        self.beginListeningIfPossible()
                    }
                }
            }
        default:
            micGranted = false
            micAllowed = false
            micMessage = Self.micDeniedMessage
            if phase == .listening || phase == .transcribing {
                teardownListener()
                phase = .idle
            }
        }
    }

    func retryMicrophone() {
        requestMicrophoneIfNeeded()
        if micGranted, phase == .idle { beginListeningIfPossible() }
    }

    func openMicrophoneSettings() {
        if let url = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone") {
            NSWorkspace.shared.open(url)
        }
    }

    // MARK: Listening (one warm session, paused while Skydive thinks/acts/speaks)

    func panelVisibilityChanged(_ visible: Bool) {
        panelVisible = visible
        if visible {
            if phase == .failed {
                connect()
            } else if phase == .idle {
                beginListeningIfPossible()
            }
        } else {
            resumeTask?.cancel()
            teardownListener()
            if phase == .listening || phase == .transcribing {
                phase = .idle
            }
        }
    }

    /// Starts listening or resumes the paused session. Never called while a task is running.
    private func beginListeningIfPossible() {
        guard started, panelVisible, autoListen, engineStatus != nil else { return }
        guard phase == .idle else { return }
        guard micGranted else { return }
        guard LocalConfig.openAIKey != nil else {
            micMessage = "Para eu ouvir, guarde sua chave da OpenAI em ~/.config/skydive/openai_key."
            phase = .idle
            return
        }
        micMessage = nil
        if let existing = listener {
            existing.resumeCapture()
        } else {
            let voice = VoiceListener(apiKey: LocalConfig.openAIKey ?? "", model: LocalConfig.transcriptionModel, prompt: LocalConfig.transcriptionPrompt, holdAtStart: false)
            wire(voice)
            listener = voice
            voice.start()
        }
        liveTranscript = ""
        phase = .listening
    }

    private func wire(_ voice: VoiceListener) {
        voice.onLevel = { [weak self] level in
            self?.audioLevel = level
        }
        voice.onPartial = { [weak self] text in
            guard let self, self.phase == .listening || self.phase == .transcribing else { return }
            self.liveTranscript = text
        }
        voice.onSpeechEnd = { [weak self] in
            guard let self, self.phase == .listening else { return }
            self.phase = .transcribing
            self.audioLevel = 0
        }
        voice.onFinal = { [weak self] text, latencyMs in
            self?.handleFinalTranscript(text, latencyMs: latencyMs)
        }
        voice.onFailure = { [weak self] message in
            self?.handleListeningFailure(message)
        }
        voice.onShortTap = { [weak self] in
            self?.handleShortTap()
        }
    }

    /// Closes the microphone session completely (used when listening is turned off or after errors).
    private func teardownListener() {
        listener?.stop()
        listener = nil
        audioLevel = 0
    }

    private func scheduleResume(after delay: Double = 0.32) {
        resumeTask?.cancel()
        guard autoListen, panelVisible else { return }
        resumeTask = Task { [weak self] in
            try? await Task.sleep(nanoseconds: UInt64(delay * 1_000_000_000))
            guard !Task.isCancelled, let self else { return }
            self.beginListeningIfPossible()
        }
    }

    private func handleShortTap() {
        audioLevel = 0
        liveTranscript = ""
        if autoListen && panelVisible && engineStatus != nil {
            phase = .listening
        } else {
            teardownListener()
            if phase == .listening || phase == .transcribing { phase = .idle }
        }
    }

    private func handleListeningFailure(_ message: String) {
        teardownListener()
        liveTranscript = ""
        let permanent = message.localizedCaseInsensitiveContains("permiss") || message.localizedCaseInsensitiveContains("chave")
        if permanent {
            micMessage = message
            phase = .idle
            return
        }
        // A network hiccup should not fill the conversation with identical errors.
        if lastFailureLine != message {
            lastFailureLine = message
            append(.error, message)
        }
        phase = .idle
        if autoListen { scheduleResume(after: 2.5) }
    }

    // MARK: Utterances and tasks

    private func handleFinalTranscript(_ text: String, latencyMs: Double) {
        guard phase == .listening || phase == .transcribing else { return }
        liveTranscript = ""
        audioLevel = 0
        lastTranscriptionMs = latencyMs
        lastFailureLine = nil
        let clean = text.trimmedSpeech
        guard !clean.isEmpty else {
            phase = .idle
            scheduleResume(after: 0.15)
            return
        }
        append(.user, clean)
        submitUtterance(clean)
    }

    /// Called by the keyboard fallback field.
    func sendTyped() {
        let text = typedText.trimmedSpeech
        guard !text.isEmpty else { return }
        guard phase == .idle || phase == .listening || phase == .speaking else { return }
        typedText = ""
        if phase == .speaking {
            speech.stop()
            phase = .idle
        }
        resumeTask?.cancel()
        listener?.pauseCapture()
        liveTranscript = ""
        audioLevel = 0
        phase = .idle
        append(.user, text)
        submitUtterance(text)
    }

    private func submitUtterance(_ text: String) {
        let context = buildContext(excludingTrailingUserText: text)
        if retryAvailable, let previous = lastRawTask, Self.isContinueCommand(text) {
            retryAvailable = false
            Task { await runTask(previous, context: lastRawContext, displayTask: previous) }
            return
        }
        retryAvailable = false
        lastRawTask = text
        lastRawContext = context
        Task { await runTask(text, context: context, displayTask: text) }
    }

    private static func isContinueCommand(_ text: String) -> Bool {
        let folded = text.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: Locale(identifier: "pt_BR"))
        let cleaned = folded.components(separatedBy: CharacterSet.alphanumerics.inverted).filter { !$0.isEmpty }.joined(separator: " ")
        let options: Set<String> = ["continua", "continue", "continuar", "pode continuar", "tenta de novo", "tente de novo", "tentar de novo", "de novo", "mais uma vez", "pode tentar de novo"]
        return options.contains(cleaned)
    }

    func retryLastTask() {
        guard let original = lastRawTask else { return }
        guard phase == .idle || phase == .listening else { return }
        resumeTask?.cancel()
        speech.stop()
        listener?.pauseCapture()
        liveTranscript = ""
        audioLevel = 0
        retryAvailable = false
        append(.info, "Tentando de novo…")
        let context = lastRawContext
        Task { await runTask(original, context: context, displayTask: original) }
    }

    private func runTask(_ text: String, context: String, displayTask: String) async {
        guard phase != .working && phase != .confirming && phase != .starting else { return }
        resumeTask?.cancel()
        pollTask?.cancel()
        confirmation = nil
        retryAvailable = false
        seenEvents = 0
        lastSubmittedTask = text
        currentTaskID = nil
        phase = .working
        let mode = actLive ? "live" : "dry_run"
        do {
            let snapshot = try await client.submit(task: text, mode: mode, context: context)
            currentTaskID = snapshot.id
            if apply(snapshot) { return }
            startPolling(taskID: snapshot.id)
        } catch let failure as EngineFailure {
            handleTaskFailure(failure)
        } catch {
            handleTaskFailure(.server("Não consegui começar a tarefa: \(error.localizedDescription)"))
        }
    }

    private func handleTaskFailure(_ failure: EngineFailure) {
        currentTaskID = nil
        confirmation = nil
        let message = failure.errorDescription ?? "Algo deu errado ao falar com o motor."
        append(.error, message)
        if case .offline = failure {
            engineStatus = nil
            engineMessage = "Perdi a ligação com o motor do Skydive. Tentando abrir de novo…"
            phase = .failed
            connect()
            return
        }
        phase = .idle
        scheduleResume(after: 0.8)
    }

    private func startPolling(taskID: String) {
        pollTask?.cancel()
        pollTask = Task { [weak self] in
            var misses = 0
            while !Task.isCancelled {
                guard let self else { return }
                do {
                    let snapshot = try await self.client.task(id: taskID)
                    misses = 0
                    if self.apply(snapshot) { return }
                } catch let failure as EngineFailure {
                    if case .offline = failure {
                        misses += 1
                        if misses >= 4 {
                            self.handleTaskFailure(.server("Perdi a ligação com o motor do Skydive no meio da tarefa."))
                            return
                        }
                    } else {
                        self.handleTaskFailure(failure)
                        return
                    }
                } catch {
                    self.handleTaskFailure(.server("Não consegui acompanhar a tarefa."))
                    return
                }
                try? await Task.sleep(nanoseconds: 150_000_000)
            }
        }
    }

    /// Applies a task snapshot to the conversation. Returns true when polling should stop.
    @discardableResult
    private func apply(_ snapshot: TaskSnapshot) -> Bool {
        let events = snapshot.events ?? []
        if seenEvents < events.count {
            for event in events[seenEvents...] {
                handle(event)
            }
            seenEvents = events.count
        }

        if snapshot.status == "waiting_confirmation" {
            if confirmation == nil {
                let reason = (snapshot.pending_reason?.trimmedSpeech.isEmpty == false)
                    ? snapshot.pending_reason!.trimmedSpeech
                    : lastConfirmationReason(events) ?? "Essa ação pode ser difícil de desfazer."
                let request = ConfirmationRequest(taskID: snapshot.id, reason: reason)
                confirmation = request
                phase = .confirming
                audioLevel = 0
                if voiceReplies {
                    speech.speak("Preciso da sua confirmação. \(reason)") {}
                }
            }
            return true
        }

        switch snapshot.status {
        case "done", "cancelled", "paused_takeover", "error", "stopped", "needs_user", "max_steps", "needs_confirmation":
            finish(snapshot)
            return true
        default:
            return false
        }
    }

    private func handle(_ event: TaskEvent) {
        switch event.type {
        case "action":
            let text = (event.detail?.trimmedSpeech.isEmpty == false ? event.detail! : event.message ?? "").trimmedSpeech
            if !text.isEmpty { append(.action, text) }
        case "info":
            if let detail = event.detail?.trimmedSpeech, !detail.isEmpty, event.message == "Ajustando o plano" {
                append(.info, detail)
            }
        case "plan":
            if event.message == "Atalho instantâneo" {
                append(.info, "Atalho instantâneo, sem chamar o modelo.")
            }
        default:
            break
        }
    }

    private func lastConfirmationReason(_ events: [TaskEvent]) -> String? {
        events.last(where: { $0.type == "confirmation" })?.detail?.trimmedSpeech
    }

    private func finish(_ snapshot: TaskSnapshot) {
        pollTask?.cancel()
        pollTask = nil
        currentTaskID = nil
        confirmation = nil
        liveTranscript = ""
        audioLevel = 0
        let say = snapshot.say?.trimmedSpeech ?? ""
        let duration = snapshot.timings?.total_ms ?? snapshot.elapsed_ms
        let meta = duration.map { Self.formatDuration($0) }

        switch snapshot.status {
        case "done":
            let reply = say.isEmpty ? "Prontinho." : say
            append(.assistant, reply, meta: meta)
            finishWithSpeech(reply)
        case "needs_user":
            let question = say.isEmpty ? (snapshot.pending_reason?.trimmedSpeech.isEmpty == false ? snapshot.pending_reason! : "O que você quer fazer?") : say
            append(.assistant, question, meta: meta)
            finishWithSpeech(question)
        case "paused_takeover":
            let message = say.isEmpty ? "Parei para não atrapalhar você." : say
            append(.assistant, message + " Quer que eu continue?", meta: meta)
            retryAvailable = true
            finishWithSpeech(message + " Quer que eu continue?")
        case "cancelled":
            let message = say.isEmpty ? "Tudo bem, não executei nada." : say
            append(.assistant, message, meta: meta)
            finishWithSpeech(message)
        case "stopped":
            let message = say.isEmpty ? "Parei." : say
            append(.assistant, message, meta: meta)
            finishWithSpeech(message)
        case "max_steps":
            let message = say.isEmpty ? "Parei porque dei muitos passos sem terminar." : say
            append(.assistant, message, meta: meta)
            finishWithSpeech(message)
        case "needs_confirmation":
            let reason = snapshot.pending_reason?.trimmedSpeech.isEmpty == false ? snapshot.pending_reason! : "Essa ação precisa da sua confirmação."
            let text = "Preciso da sua confirmação: \(reason)"
            append(.assistant, text, meta: meta)
            finishWithSpeech(text)
        case "error":
            let message = snapshot.error?.trimmedSpeech.isEmpty == false ? snapshot.error! : (say.isEmpty ? "Algo deu errado." : say)
            append(.error, message)
            phase = .idle
            scheduleResume(after: 0.8)
        default:
            if !say.isEmpty { append(.assistant, say, meta: meta) }
            phase = .idle
            scheduleResume(after: 0.5)
        }
    }

    private func finishWithSpeech(_ text: String) {
        if voiceReplies && !text.trimmedSpeech.isEmpty {
            phase = .speaking
            speech.speak(text) { [weak self] in
                self?.speechFinished()
            }
        } else {
            phase = .idle
            scheduleResume(after: 0.3)
        }
    }

    private func speechFinished() {
        guard phase == .speaking else { return }
        phase = .idle
        scheduleResume(after: 0.3)
    }

    // MARK: Confirmation

    func answerConfirmation(_ approve: Bool) async {
        guard let request = confirmation else { return }
        speech.stop()
        confirmation = nil
        phase = .working
        do {
            _ = try await client.confirm(id: request.taskID, approve: approve)
            currentTaskID = request.taskID
            startPolling(taskID: request.taskID)
        } catch let failure as EngineFailure {
            handleTaskFailure(failure)
        } catch {
            handleTaskFailure(.server("Não consegui enviar sua resposta."))
        }
    }

    // MARK: Controls

    func stopCurrent() {
        resumeTask?.cancel()
        if let taskID = currentTaskID, phase == .working || phase == .confirming {
            speech.stop()
            confirmation = nil
            phase = .working
            Task { [weak self] in
                guard let self else { return }
                _ = try? await self.client.stop(id: taskID)
                self.startPolling(taskID: taskID)
            }
            return
        }
        if phase == .speaking {
            speech.stop()
            phase = .idle
            scheduleResume(after: 0.25)
            return
        }
        if phase == .listening || phase == .transcribing {
            teardownListener() // closing the socket also cancels a pending transcript
            liveTranscript = ""
            phase = .idle
            scheduleResume(after: 0.25)
        }
    }

    func newConversation() {
        guard phase != .working && phase != .confirming && phase != .transcribing && phase != .speaking else { return }
        resumeTask?.cancel()
        if listener != nil {
            listener?.pauseCapture()
        } else {
            teardownListener()
        }
        liveTranscript = ""
        audioLevel = 0
        messages.removeAll()
        dialogue.removeAll()
        confirmation = nil
        retryAvailable = false
        lastRawTask = nil
        lastRawContext = ""
        lastSubmittedTask = nil
        lastFailureLine = nil
        engineMessage = engineStatus == nil ? engineMessage : nil
        phase = engineStatus == nil ? .failed : .idle
        if engineStatus == nil { connect() } else { scheduleResume(after: 0.12) }
    }

    // MARK: Push-to-talk

    func pressTalk() {
        guard engineStatus != nil, started else { return }
        if phase == .speaking {
            speech.stop()
            phase = .idle
        }
        guard phase == .idle || phase == .listening else { return }
        guard micGranted else {
            if AVCaptureDevice.authorizationStatus(for: .audio) == .notDetermined {
                requestMicrophoneIfNeeded()
            } else if micMessage == nil {
                micMessage = Self.micDeniedMessage
            }
            return
        }
        guard LocalConfig.openAIKey != nil else {
            micMessage = "Para eu ouvir, guarde sua chave da OpenAI em ~/.config/skydive/openai_key."
            return
        }
        resumeTask?.cancel()
        if let existing = listener {
            existing.beginHold()
        } else {
            micMessage = nil
            let voice = VoiceListener(apiKey: LocalConfig.openAIKey ?? "", model: LocalConfig.transcriptionModel, prompt: LocalConfig.transcriptionPrompt, holdAtStart: true)
            wire(voice)
            listener = voice
            voice.start()
        }
        liveTranscript = ""
        phase = .listening
        isHolding = true
    }

    func releaseTalk() {
        guard isHolding else { return }
        isHolding = false
        listener?.endHold()
    }

    func suggestionTapped(_ text: String) {
        guard phase == .idle || phase == .listening || phase == .speaking else { return }
        if phase == .speaking {
            speech.stop()
            phase = .idle
        }
        resumeTask?.cancel()
        listener?.pauseCapture()
        liveTranscript = ""
        audioLevel = 0
        phase = .idle
        append(.user, text)
        submitUtterance(text)
    }

    // MARK: Conversation memory (bounded)

    /// Compact context from previous turns only. Bounded in size so long chats never grow the prompt
    /// without limit: recent turns keep more detail, older ones collapse into a short summary.
    private func buildContext(excludingTrailingUserText current: String?) -> String {
        var turns = dialogue
        if let current, let last = turns.last, last.speaker == "Pessoa", last.text == current {
            turns.removeLast()
        }
        guard !turns.isEmpty else { return "" }
        let recent = turns.suffix(contextRecentTurns)
        let older = turns.dropLast(recent.count)
        var lines: [String] = []
        if !older.isEmpty {
            var compact: [String] = []
            var budget = contextSummaryChars
            for turn in older.reversed() {
                let label = turn.speaker == "Pessoa" ? "P" : "S"
                let piece = "\(label): \(Self.clip(turn.text, 72))"
                if piece.count + 2 > budget { break }
                compact.insert(piece, at: 0)
                budget -= piece.count + 2
            }
            if !compact.isEmpty {
                lines.append("Mensagens mais antigas (resumo):")
                lines.append(compact.joined(separator: "\n"))
            }
        }
        lines.append("Mensagens recentes:")
        for turn in recent {
            lines.append("\(turn.speaker): \(Self.clip(turn.text, contextPerTurnChars))")
        }
        var context = lines.joined(separator: "\n")
        if context.count > contextMaxChars {
            context = String(context.suffix(contextMaxChars))
        }
        return context
    }

    private static func clip(_ text: String, _ limit: Int) -> String {
        let flat = text.replacingOccurrences(of: "\n", with: " ").replacingOccurrences(of: "\r", with: " ").trimmedSpeech
        guard flat.count > limit else { return flat }
        return String(flat.prefix(max(0, limit - 1))) + "…"
    }

    // MARK: Helpers

    private func append(_ role: ChatRole, _ text: String, meta: String? = nil) {
        messages.append(ChatMessage(role: role, text: text, meta: meta))
        if role == .user { dialogue.append(Turn(speaker: "Pessoa", text: text)) }
        if role == .assistant { dialogue.append(Turn(speaker: "Skydive", text: text)) }
        if dialogue.count > 80 { dialogue.removeFirst(dialogue.count - 80) }
        if messages.count > 120 { messages.removeFirst(messages.count - 120) }
    }

    private static func formatDuration(_ milliseconds: Double) -> String {
        if milliseconds < 1000 {
            return "\(Int(milliseconds.rounded())) ms"
        }
        let seconds = String(format: "%.1f", milliseconds / 1000.0)
        return seconds.replacingOccurrences(of: ".", with: ",") + " s"
    }

    var micBannerVisible: Bool {
        engineStatus != nil && !micAllowed
    }

    var micPromptPending: Bool {
        AVCaptureDevice.authorizationStatus(for: .audio) == .notDetermined
    }

    var isBusy: Bool {
        phase == .working || phase == .confirming || phase == .transcribing
    }

    var statusTitle: String {
        switch phase {
        case .starting: return "Acendendo os motores"
        case .listening: return liveTranscript.isEmpty ? "Pode falar" : "Ouvindo você"
        case .transcribing: return "Entendendo…"
        case .working: return "Agindo no computador"
        case .confirming: return "Preciso do seu ok"
        case .speaking: return "Respondendo"
        case .idle: return autoListen ? "Pronto para ouvir" : "Microfone pausado"
        case .failed: return "Motor indisponível"
        }
    }

    var statusHint: String {
        switch phase {
        case .starting: return "Abrindo o motor local…"
        case .listening:
            return liveTranscript.isEmpty ? "Fale do seu jeito. Estou ouvindo." : "Quando você parar de falar, eu ajo."
        case .transcribing: return "Anotando o que você disse…"
        case .working: return "Olhando a tela e agindo por você."
        case .confirming: return "Só faço essa ação com o seu ok."
        case .speaking: return "Toque no microfone para me interromper."
        case .idle:
            if let micMessage { return micMessage }
            if autoListen || isHolding { return "Segure o microfone para falar." }
            return "Ligue o microfone ou segure para falar."
        case .failed: return engineMessage ?? "Não consegui abrir o motor."
        }
    }
}
