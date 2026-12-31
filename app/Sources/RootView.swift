import AppKit
import SwiftUI

// MARK: - Palette

extension Color {
    init(hex: UInt32, alpha: Double = 1) {
        self.init(
            .sRGB,
            red: Double((hex >> 16) & 0xff) / 255.0,
            green: Double((hex >> 8) & 0xff) / 255.0,
            blue: Double(hex & 0xff) / 255.0,
            opacity: alpha
        )
    }

    static let skyBg0 = Color(hex: 0x050A12)
    static let skyBg1 = Color(hex: 0x0C1728)
    static let skyCard = Color(hex: 0x121F33)
    static let skyCyan = Color(hex: 0x66E6FF)
    static let skyBlue = Color(hex: 0x2B9DFF)
    static let skyAmber = Color(hex: 0xFFB454)
    static let skyCoral = Color(hex: 0xFF6B7A)
    static let skyGreen = Color(hex: 0x62E3A4)
    static let skyText = Color(hex: 0xEDF6FF)
    static let skyMuted = Color(hex: 0x90A7C4)
}

// MARK: - Root

struct RootView: View {
    @EnvironmentObject var model: AppModel
    var onClose: (() -> Void)?

    var body: some View {
        ZStack {
            background
            VStack(spacing: 0) {
                header
                    .padding(.horizontal, 18)
                    .padding(.top, 15)
                    .padding(.bottom, 9)
                modeBar
                    .padding(.horizontal, 18)
                    .padding(.bottom, 6)
                conversation
                if let request = model.confirmation {
                    confirmCard(request)
                        .padding(.horizontal, 16)
                        .padding(.top, 8)
                        .transition(.move(edge: .bottom).combined(with: .opacity))
                }
                if model.retryAvailable && model.phase == .idle && model.confirmation == nil {
                    Button { model.retryLastTask() } label: {
                        Label("Tentar de novo", systemImage: "arrow.clockwise")
                            .font(.system(size: 13, weight: .semibold, design: .rounded))
                            .foregroundStyle(Color.skyCyan)
                            .padding(.horizontal, 14)
                            .padding(.vertical, 8)
                            .background(Capsule().fill(Color.skyCyan.opacity(0.12)))
                            .overlay(Capsule().stroke(Color.skyCyan.opacity(0.35), lineWidth: 1))
                    }
                    .buttonStyle(.plain)
                    .padding(.top, 8)
                    .transition(.opacity)
                }
                controls
                    .padding(.horizontal, 18)
                    .padding(.top, 8)
                    .padding(.bottom, 16)
            }
        }
        .frame(minWidth: 380, minHeight: 560)
        .clipShape(RoundedRectangle(cornerRadius: 24, style: .continuous))
        .preferredColorScheme(.dark)
        .animation(.easeOut(duration: 0.22), value: model.confirmation)
        .animation(.easeOut(duration: 0.2), value: model.retryAvailable)
    }

    // MARK: Background

    private var background: some View {
        ZStack {
            LinearGradient(colors: [Color.skyBg1, Color.skyBg0], startPoint: .topLeading, endPoint: .bottomTrailing)
            GeometryReader { geo in
                Circle()
                    .fill(Color.skyBlue.opacity(0.20))
                    .frame(width: geo.size.width * 0.95)
                    .blur(radius: 95)
                    .offset(x: geo.size.width * 0.45, y: -geo.size.height * 0.28)
                Circle()
                    .fill(Color.skyAmber.opacity(0.09))
                    .frame(width: geo.size.width * 0.8)
                    .blur(radius: 110)
                    .offset(x: -geo.size.width * 0.32, y: geo.size.height * 0.72)
            }
            RoundedRectangle(cornerRadius: 24, style: .continuous)
                .stroke(Color.white.opacity(0.09), lineWidth: 1)
        }
        .ignoresSafeArea()
    }

    // MARK: Header

    private var header: some View {
        HStack(alignment: .center, spacing: 10) {
            logo
            VStack(alignment: .leading, spacing: 1) {
                Text("Vigia")
                    .font(.system(size: 19, weight: .bold, design: .rounded))
                    .foregroundStyle(Color.skyText)
                HStack(spacing: 5) {
                    Circle()
                        .fill(statusColor)
                        .frame(width: 6, height: 6)
                        .shadow(color: statusColor.opacity(0.8), radius: 3)
                    Text(model.statusTitle)
                        .font(.system(size: 11.5, weight: .medium))
                        .foregroundStyle(Color.skyMuted)
                        .lineLimit(1)
                }
            }
            Spacer(minLength: 4)
            if let onClose {
                Button(action: onClose) {
                    Image(systemName: "xmark")
                        .font(.system(size: 11, weight: .bold))
                        .foregroundStyle(Color.skyMuted)
                        .frame(width: 28, height: 28)
                        .background(Circle().fill(Color.white.opacity(0.05)))
                        .overlay(Circle().stroke(Color.white.opacity(0.08), lineWidth: 1))
                }
                .buttonStyle(.plain)
                .help("Esconder o Vigia (ele continua no menu de cima)")
            }
        }
    }

    private var logo: some View {
        Canvas { context, size in
            let s = min(size.width, size.height) / 48.0
            var arc = Path()
            arc.move(to: CGPoint(x: 10 * s, y: 22 * s))
            arc.addCurve(
                to: CGPoint(x: 38 * s, y: 22 * s),
                control1: CGPoint(x: 14 * s, y: 14 * s),
                control2: CGPoint(x: 34 * s, y: 14 * s)
            )
            var mark = Path()
            mark.move(to: CGPoint(x: 17 * s, y: 22 * s))
            mark.addLine(to: CGPoint(x: 24 * s, y: 37 * s))
            mark.addLine(to: CGPoint(x: 31 * s, y: 22 * s))
            let stroke = StrokeStyle(lineWidth: 3.2 * s, lineCap: .round, lineJoin: .round)
            context.stroke(arc, with: .color(Color(hex: 0x04101E)), style: stroke)
            context.stroke(mark, with: .color(Color(hex: 0x04101E)), style: stroke)
            let dot = CGRect(x: (24 - 2.4) * s, y: (40 - 2.4) * s, width: 4.8 * s, height: 4.8 * s)
            context.fill(Path(ellipseIn: dot), with: .color(Color(hex: 0xFFB454)))
        }
        .frame(width: 35, height: 35)
        .background(
            RoundedRectangle(cornerRadius: 11, style: .continuous)
                .fill(LinearGradient(colors: [Color(hex: 0x9AF1FF), Color(hex: 0x39B9FF)], startPoint: .topLeading, endPoint: .bottomTrailing))
        )
        .shadow(color: Color(hex: 0x2BB7FF).opacity(0.35), radius: 8, x: 0, y: 4)
    }

    private var statusColor: Color {
        switch model.phase {
        case .starting: return .skyAmber
        case .listening: return .skyCyan
        case .transcribing, .working: return .skyAmber
        case .confirming: return .skyAmber
        case .speaking: return .skyGreen
        case .idle: return model.autoListen ? .skyGreen : .skyMuted
        case .failed: return .skyCoral
        }
    }

    // MARK: Mode bar + engine pill

    private var modeBar: some View {
        HStack(spacing: 8) {
            HStack(spacing: 2) {
                modeButton(title: "Agir", icon: "airplane", active: model.actLive, tint: .skyAmber, help: "Age no computador de verdade. Ações de risco pedem o seu ok.") {
                    guard !modelBusy else { return }
                    model.actLive = true
                }
                modeButton(title: "Simular", icon: "eye", active: !model.actLive, tint: .skyCyan, help: "Simula a tarefa sem clicar nem digitar.") {
                    guard !modelBusy else { return }
                    model.actLive = false
                }
            }
            .padding(3)
            .background(Capsule().fill(Color.white.opacity(0.05)))
            .overlay(Capsule().stroke(Color.white.opacity(0.07), lineWidth: 1))
            .opacity(modelBusy ? 0.55 : 1)

            Spacer(minLength: 4)
            enginePill
        }
    }

    private var modelBusy: Bool {
        model.phase == .working || model.phase == .confirming || model.phase == .transcribing || model.phase == .speaking
    }

    private func modeButton(title: String, icon: String, active: Bool, tint: Color, help: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 5) {
                Image(systemName: icon).font(.system(size: 11, weight: .semibold))
                Text(title).font(.system(size: 12, weight: .semibold, design: .rounded))
            }
            .foregroundStyle(active ? Color.skyText : Color.skyMuted)
            .padding(.horizontal, 11)
            .padding(.vertical, 5)
            .background(
                Capsule().fill(active ? tint.opacity(0.20) : Color.clear)
            )
            .overlay(
                Capsule().stroke(active ? tint.opacity(0.42) : Color.clear, lineWidth: 1)
            )
            .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        .help(help)
    }

    private var enginePill: some View {
        let status = model.engineStatus
        let label = providerLabel(status?.provider)
        let modelName = shortModel(status?.model)
        return HStack(spacing: 5) {
            Circle()
                .fill(status == nil ? Color.skyCoral : Color.skyGreen)
                .frame(width: 6, height: 6)
            Text(status == nil ? "motor fechado" : "\(label) · \(modelName)")
                .font(.system(size: 10.5, weight: .medium, design: .rounded))
                .foregroundStyle(Color.skyMuted)
                .lineLimit(1)
        }
        .padding(.horizontal, 9)
        .padding(.vertical, 5)
        .background(Capsule().fill(Color.white.opacity(0.05)))
        .overlay(Capsule().stroke(Color.white.opacity(0.08), lineWidth: 1))
        .help(status == nil ? "O motor local não está respondendo" : "Modelo que planeja as ações: \(status?.model ?? "") · reserva: \(status?.fallback_model ?? "nenhuma")")
    }

    private func providerLabel(_ raw: String?) -> String {
        switch (raw ?? "").lowercased() {
        case "openai": return "OpenAI"
        case "anthropic": return "Claude"
        case "openrouter": return "OpenRouter"
        case "demo": return "Demo"
        default: return "Motor"
        }
    }

    private func shortModel(_ raw: String?) -> String {
        guard let raw, !raw.isEmpty else { return "…" }
        let tail = raw.split(separator: "/").last.map(String.init) ?? raw
        return tail.count > 17 ? String(tail.prefix(16)) + "…" : tail
    }

    // MARK: Conversation

    @ViewBuilder
    private var conversation: some View {
        if model.engineStatus == nil {
            engineUnavailable
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        } else {
            ScrollViewReader { proxy in
                ScrollView(.vertical, showsIndicators: false) {
                    LazyVStack(alignment: .leading, spacing: 10) {
                        if showEmptyState { emptyState }
                        ForEach(model.messages) { message in
                            MessageRow(message: message)
                                .transition(.opacity.combined(with: .move(edge: .bottom)))
                        }
                        if !model.liveTranscript.trimmedSpeech.isEmpty && (model.phase == .listening || model.phase == .transcribing) {
                            liveBubble
                        }
                        if model.phase == .transcribing && model.liveTranscript.trimmedSpeech.isEmpty {
                            ActivityRow(title: "Entendendo o que você disse")
                        }
                        if model.phase == .working && model.confirmation == nil {
                            ActivityRow(title: model.actLive ? "Olhando a tela e agindo" : "Simulando a tarefa")
                        }
                        Color.clear.frame(height: 1).id("bottom")
                    }
                    .padding(.horizontal, 18)
                    .padding(.top, 12)
                    .padding(.bottom, 6)
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
                .onChange(of: model.messages.count) { _, _ in scrollToBottom(proxy) }
                .onChange(of: model.liveTranscript) { _, _ in scrollToBottom(proxy) }
                .onChange(of: model.phase) { _, _ in scrollToBottom(proxy) }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }

    private var showEmptyState: Bool {
        model.messages.isEmpty && model.liveTranscript.trimmedSpeech.isEmpty && (model.phase == .idle || model.phase == .listening)
    }

    private func scrollToBottom(_ proxy: ScrollViewProxy) {
        DispatchQueue.main.async {
            withAnimation(.easeOut(duration: 0.2)) {
                proxy.scrollTo("bottom", anchor: .bottom)
            }
        }
    }

    private var engineUnavailable: some View {
        VStack(spacing: 12) {
            if model.phase == .failed {
                Image(systemName: "bolt.slash.fill")
                    .font(.system(size: 26, weight: .semibold))
                    .foregroundStyle(Color.skyCoral)
                Text("O motor não abriu")
                    .font(.system(size: 18, weight: .bold, design: .rounded))
                    .foregroundStyle(Color.skyText)
                Text(model.engineMessage ?? "Não consegui abrir o motor do Vigia.")
                    .font(.system(size: 13))
                    .foregroundStyle(Color.skyMuted)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                    .frame(maxWidth: 300)
                Button {
                    model.connect()
                } label: {
                    Text("Tentar abrir de novo")
                        .font(.system(size: 13, weight: .semibold, design: .rounded))
                        .foregroundStyle(Color.skyText)
                        .padding(.horizontal, 16)
                        .padding(.vertical, 9)
                        .background(Capsule().fill(Color.skyBlue.opacity(0.30)))
                        .overlay(Capsule().stroke(Color.skyCyan.opacity(0.45), lineWidth: 1))
                }
                .buttonStyle(.plain)
                .padding(.top, 2)
            } else {
                ProgressView()
                    .controlSize(.small)
                Text("Abrindo o motor do Vigia…")
                    .font(.system(size: 13, weight: .medium))
                    .foregroundStyle(Color.skyMuted)
            }
        }
        .padding(.horizontal, 24)
    }

    private var emptyState: some View {
        VStack(spacing: 12) {
            ZStack {
                Circle()
                    .fill(RadialGradient(colors: [Color.skyCyan.opacity(0.28), Color.skyBlue.opacity(0.04)], center: .center, startRadius: 2, endRadius: 44))
                    .frame(width: 82, height: 82)
                Circle()
                    .stroke(Color.skyCyan.opacity(0.22), lineWidth: 1)
                    .frame(width: 82, height: 82)
                Image(systemName: "waveform")
                    .font(.system(size: 29, weight: .semibold))
                    .foregroundStyle(Color.skyCyan)
            }
            .padding(.top, 14)
            Text("Fale comigo.")
                .font(.system(size: 27, weight: .bold, design: .rounded))
                .foregroundStyle(Color.skyText)
            Text("Diga o que você quer fazer no Mac.\nEu abro, clico e escrevo por você.")
                .font(.system(size: 13.5))
                .foregroundStyle(Color.skyMuted)
                .multilineTextAlignment(.center)
                .lineSpacing(3)
            FlowLayout(spacing: 7) {
                suggestion(label: "Role para baixo", icon: "arrow.down", task: "role para baixo")
                suggestion(label: "Abra o Safari", icon: "safari", task: "abra o Safari")
                suggestion(label: "Nova aba", icon: "plus.rectangle.on.rectangle", task: "nova aba")
                suggestion(label: "Digite bom dia", icon: "keyboard", task: "digite: bom dia")
            }
            .frame(maxWidth: 310)
            .padding(.top, 6)
        }
        .frame(maxWidth: .infinity)
        .padding(.bottom, 8)
    }

    private func suggestion(label: String, icon: String, task: String) -> some View {
        Button {
            model.suggestionTapped(task)
        } label: {
            HStack(spacing: 5) {
                Image(systemName: icon).font(.system(size: 10.5, weight: .semibold))
                Text(label).font(.system(size: 12, weight: .medium))
            }
            .foregroundStyle(Color.skyText.opacity(0.92))
            .padding(.horizontal, 11)
            .padding(.vertical, 7)
            .background(Capsule().fill(Color.white.opacity(0.06)))
            .overlay(Capsule().stroke(Color.white.opacity(0.09), lineWidth: 1))
        }
        .buttonStyle(.plain)
        .help("Enviar: \(task)")
    }

    private var liveBubble: some View {
        HStack(alignment: .bottom) {
            Spacer(minLength: 44)
            VStack(alignment: .trailing, spacing: 4) {
                Text(model.phase == .transcribing ? "Você disse" : "Ouvindo você")
                    .font(.system(size: 10.5, weight: .semibold, design: .rounded))
                    .foregroundStyle(Color.skyCyan.opacity(0.85))
                Text(model.liveTranscript)
                    .font(.system(size: 14.5))
                    .foregroundStyle(Color.skyText)
                    .padding(.horizontal, 13)
                    .padding(.vertical, 10)
                    .background(
                        RoundedRectangle(cornerRadius: 17, style: .continuous)
                            .fill(LinearGradient(colors: [Color.skyCyan.opacity(0.20), Color.skyBlue.opacity(0.12)], startPoint: .topLeading, endPoint: .bottomTrailing))
                    )
                    .overlay(
                        RoundedRectangle(cornerRadius: 17, style: .continuous)
                            .stroke(Color.skyCyan.opacity(0.40), lineWidth: 1)
                    )
                    .fixedSize(horizontal: false, vertical: true)
            }
            .frame(maxWidth: 310, alignment: .trailing)
        }
        .transition(.opacity.combined(with: .move(edge: .bottom)))
    }

    // MARK: Confirmation card

    private func confirmCard(_ request: ConfirmationRequest) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 8) {
                Image(systemName: "hand.raised.fill")
                    .font(.system(size: 13, weight: .bold))
                    .foregroundStyle(Color.skyAmber)
                Text("Posso fazer isso?")
                    .font(.system(size: 15.5, weight: .bold, design: .rounded))
                    .foregroundStyle(Color.skyText)
                Spacer()
            }
            Text(request.reason)
                .font(.system(size: 14))
                .foregroundStyle(Color.skyText.opacity(0.92))
                .fixedSize(horizontal: false, vertical: true)
            HStack(spacing: 10) {
                Button {
                    Task { await model.answerConfirmation(false) }
                } label: {
                    Text("Cancelar")
                        .font(.system(size: 13.5, weight: .semibold, design: .rounded))
                        .foregroundStyle(Color.skyText)
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 10)
                        .background(RoundedRectangle(cornerRadius: 12, style: .continuous).fill(Color.white.opacity(0.07)))
                        .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).stroke(Color.white.opacity(0.12), lineWidth: 1))
                }
                .buttonStyle(.plain)
                .keyboardShortcut(.cancelAction)
                Button {
                    Task { await model.answerConfirmation(true) }
                } label: {
                    Text("Pode fazer")
                        .font(.system(size: 13.5, weight: .bold, design: .rounded))
                        .foregroundStyle(Color(hex: 0x231503))
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 10)
                        .background(RoundedRectangle(cornerRadius: 12, style: .continuous).fill(LinearGradient(colors: [Color(hex: 0xFFD28A), Color.skyAmber], startPoint: .top, endPoint: .bottom)))
                }
                .buttonStyle(.plain)
            }
        }
        .padding(14)
        .background(
            RoundedRectangle(cornerRadius: 20, style: .continuous)
                .fill(Color.skyAmber.opacity(0.10))
        )
        .overlay(
            RoundedRectangle(cornerRadius: 20, style: .continuous)
                .stroke(Color.skyAmber.opacity(0.48), lineWidth: 1)
        )
    }

    // MARK: Controls

    private var controls: some View {
        VStack(spacing: 8) {
            if model.micBannerVisible { micBanner }
            if model.showTypedField { typedField }
            ZStack {
                HStack {
                    RoundIconButton(systemName: model.voiceReplies ? "speaker.wave.2.fill" : "speaker.slash.fill", active: model.voiceReplies, help: model.voiceReplies ? "Respostas faladas ligadas" : "Respostas faladas desligadas") {
                        model.voiceReplies.toggle()
                    }
                    RoundIconButton(systemName: "keyboard", active: model.showTypedField, help: "Digitar em vez de falar") {
                        withAnimation(.easeOut(duration: 0.18)) { model.showTypedField.toggle() }
                    }
                    Spacer()
                    if model.phase == .working || model.phase == .confirming || model.phase == .speaking || model.phase == .transcribing {
                        Button {
                            model.stopCurrent()
                        } label: {
                            Label("Parar", systemImage: "stop.fill")
                                .font(.system(size: 12.5, weight: .semibold, design: .rounded))
                                .foregroundStyle(Color.skyCoral)
                                .padding(.horizontal, 12)
                                .padding(.vertical, 8)
                                .background(Capsule().fill(Color.skyCoral.opacity(0.13)))
                                .overlay(Capsule().stroke(Color.skyCoral.opacity(0.35), lineWidth: 1))
                        }
                        .buttonStyle(.plain)
                        .help("Parar agora")
                    } else {
                        RoundIconButton(systemName: model.autoListen ? "ear.fill" : "ear", active: model.autoListen, help: model.autoListen ? "Estou sempre ouvindo enquanto a janela estiver aberta" : "Ouvir automaticamente") {
                            model.autoListen.toggle()
                        }
                    }
                }
                micButton
            }
            .frame(height: 104)

            WaveformBars(level: model.audioLevel, active: model.phase == .listening && (model.audioLevel > 0.12 || model.isHolding))
                .frame(height: 16)
                .padding(.top, -6)

            Text(model.statusHint)
                .font(.system(size: 12.5, weight: .medium))
                .foregroundStyle(model.micMessage != nil && model.phase == .idle ? Color.skyAmber.opacity(0.95) : Color.skyMuted)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
                .frame(maxWidth: 330)

            if !model.micBannerVisible {
                HStack(spacing: 5) {
                    Text("Segure")
                    Text("⌥⌘Espaço").font(.system(size: 10.5, weight: .bold, design: .rounded)).padding(.horizontal, 5).padding(.vertical, 1.5).background(RoundedRectangle(cornerRadius: 5).fill(Color.white.opacity(0.08)))
                    Text("em qualquer app para falar")
                }
                .font(.system(size: 10.5, weight: .medium))
                .foregroundStyle(Color.skyMuted.opacity(0.62))
            }
        }
    }

    private var micBanner: some View {
        HStack(spacing: 8) {
            Image(systemName: "mic.slash.fill")
                .font(.system(size: 12, weight: .semibold))
                .foregroundStyle(Color.skyAmber)
            Text(model.micPromptPending ? "Permita o microfone na janela do macOS." : "Preciso da sua permissão para ouvir.")
                .font(.system(size: 12, weight: .medium))
                .foregroundStyle(Color.skyText.opacity(0.92))
            Spacer(minLength: 4)
            Button("Ajustes") { model.openMicrophoneSettings() }
                .buttonStyle(.plain)
                .font(.system(size: 11.5, weight: .semibold))
                .foregroundStyle(Color.skyCyan)
            Button("Já permiti") { model.retryMicrophone() }
                .buttonStyle(.plain)
                .font(.system(size: 11.5, weight: .bold))
                .foregroundStyle(Color.skyCyan)
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 9)
        .background(RoundedRectangle(cornerRadius: 13, style: .continuous).fill(Color.skyAmber.opacity(0.10)))
        .overlay(RoundedRectangle(cornerRadius: 13, style: .continuous).stroke(Color.skyAmber.opacity(0.32), lineWidth: 1))
    }

    private var typedField: some View {
        HStack(spacing: 8) {
            TextField("Escreva o que você quer fazer…", text: $model.typedText)
                .textFieldStyle(.plain)
                .font(.system(size: 14))
                .foregroundStyle(Color.skyText)
                .onSubmit { model.sendTyped() }
                .padding(.leading, 13)
                .padding(.vertical, 10)
            Button { model.sendTyped() } label: {
                Image(systemName: "arrow.up.circle.fill")
                    .font(.system(size: 24))
                    .foregroundStyle(model.typedText.trimmedSpeech.isEmpty ? Color.skyMuted.opacity(0.45) : Color.skyCyan)
            }
            .buttonStyle(.plain)
            .padding(.trailing, 8)
            .help("Enviar (Enter)")
        }
        .background(RoundedRectangle(cornerRadius: 14, style: .continuous).fill(Color.white.opacity(0.06)))
        .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).stroke(Color.white.opacity(0.10), lineWidth: 1))
    }

    private var micButton: some View {
        let listening = model.phase == .listening || model.phase == .transcribing
        let pressing = model.phase == .idle || model.phase == .listening || model.phase == .speaking
        // Rings only animate while there is voice (or the button is held); resting at silence keeps the app light.
        let active = listening && (model.audioLevel > 0.14 || model.isHolding)
        return ZStack {
            PulseRing(active: active, delay: 0)
            PulseRing(active: active, delay: 0.75)
            Circle()
                .fill(micGradient)
                .frame(width: 84, height: 84)
                .shadow(color: micGlow.opacity(0.55), radius: 20, x: 0, y: 8)
                .scaleEffect(1.0 + (listening ? CGFloat(model.audioLevel) * 0.08 : 0))
                .overlay(
                    Circle().stroke(Color.white.opacity(0.22), lineWidth: 1)
                )
            Image(systemName: model.isHolding ? "waveform" : "mic.fill")
                .font(.system(size: 29, weight: .semibold))
                .foregroundStyle(.white)
                .shadow(color: .black.opacity(0.25), radius: 3, x: 0, y: 2)
        }
        .frame(width: 88, height: 88)
        .contentShape(Circle())
        .gesture(
            DragGesture(minimumDistance: 0)
                .onChanged { _ in
                    if pressing && !model.isHolding { model.pressTalk() }
                }
                .onEnded { _ in
                    if model.isHolding { model.releaseTalk() }
                }
        )
        .opacity(pressing ? 1 : 0.62)
        .help(model.isHolding ? "Solte para enviar" : "Segure para falar. Clique nos apps e continue falando comigo pelo atalho ⌥⌘Espaço.")
    }

    private var micGradient: LinearGradient {
        switch model.phase {
        case .listening, .transcribing:
            return LinearGradient(colors: [Color(hex: 0x8CEEFF), Color(hex: 0x2E9BFF)], startPoint: .topLeading, endPoint: .bottomTrailing)
        case .speaking:
            return LinearGradient(colors: [Color(hex: 0xFF9AA4), Color(hex: 0xEB5C70)], startPoint: .topLeading, endPoint: .bottomTrailing)
        case .working, .confirming:
            return LinearGradient(colors: [Color(hex: 0xFFD086), Color(hex: 0xF09B3A)], startPoint: .topLeading, endPoint: .bottomTrailing)
        case .idle:
            if model.autoListen && model.micAllowed {
                return LinearGradient(colors: [Color(hex: 0x2C90BF), Color(hex: 0x1B5F96)], startPoint: .topLeading, endPoint: .bottomTrailing)
            }
            return LinearGradient(colors: [Color(hex: 0x3A4D65), Color(hex: 0x24344A)], startPoint: .topLeading, endPoint: .bottomTrailing)
        default:
            return LinearGradient(colors: [Color(hex: 0x3A4D65), Color(hex: 0x24344A)], startPoint: .topLeading, endPoint: .bottomTrailing)
        }
    }

    private var micGlow: Color {
        switch model.phase {
        case .listening, .transcribing: return .skyCyan
        case .speaking: return .skyCoral
        case .working, .confirming: return .skyAmber
        default: return .skyBlue
        }
    }
}

// MARK: - Message rows

struct MessageRow: View {
    let message: ChatMessage

    var body: some View {
        switch message.role {
        case .user:
            HStack(alignment: .bottom) {
                Spacer(minLength: 44)
                Text(message.text)
                    .font(.system(size: 14.5))
                    .foregroundStyle(Color.skyText)
                    .padding(.horizontal, 13)
                    .padding(.vertical, 10)
                    .background(
                        RoundedRectangle(cornerRadius: 17, style: .continuous)
                            .fill(LinearGradient(colors: [Color.skyCyan.opacity(0.22), Color.skyBlue.opacity(0.13)], startPoint: .topLeading, endPoint: .bottomTrailing))
                    )
                    .overlay(
                        RoundedRectangle(cornerRadius: 17, style: .continuous)
                            .stroke(Color.skyCyan.opacity(0.30), lineWidth: 1)
                    )
                    .fixedSize(horizontal: false, vertical: true)
                    .frame(maxWidth: 310, alignment: .trailing)
            }
        case .assistant:
            HStack(alignment: .top, spacing: 8) {
                OrbView(size: 22)
                VStack(alignment: .leading, spacing: 4) {
                    Text(message.text)
                        .font(.system(size: 14.5))
                        .foregroundStyle(Color.skyText)
                        .lineSpacing(2)
                        .fixedSize(horizontal: false, vertical: true)
                    if let meta = message.meta, !meta.isEmpty {
                        HStack(spacing: 3) {
                            Image(systemName: "clock").font(.system(size: 9, weight: .semibold))
                            Text(meta).font(.system(size: 10.5, weight: .medium, design: .rounded))
                        }
                        .foregroundStyle(Color.skyMuted.opacity(0.8))
                    }
                }
                .padding(.horizontal, 13)
                .padding(.vertical, 10)
                .background(RoundedRectangle(cornerRadius: 17, style: .continuous).fill(Color.white.opacity(0.055)))
                .overlay(RoundedRectangle(cornerRadius: 17, style: .continuous).stroke(Color.white.opacity(0.075), lineWidth: 1))
                .frame(maxWidth: 315, alignment: .leading)
                Spacer(minLength: 16)
            }
        case .action:
            HStack(alignment: .top, spacing: 7) {
                Image(systemName: "cursorarrow.rays")
                    .font(.system(size: 10.5, weight: .semibold))
                    .foregroundStyle(Color.skyCyan.opacity(0.9))
                    .padding(.top, 1.5)
                Text(message.text)
                    .font(.system(size: 12))
                    .foregroundStyle(Color.skyMuted)
                    .lineLimit(3)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(.leading, 30)
            .padding(.trailing, 20)
        case .info:
            HStack(spacing: 7) {
                Image(systemName: "sparkles")
                    .font(.system(size: 10, weight: .semibold))
                    .foregroundStyle(Color.skyAmber.opacity(0.85))
                Text(message.text)
                    .font(.system(size: 11.5, weight: .medium))
                    .foregroundStyle(Color.skyMuted.opacity(0.9))
            }
            .padding(.leading, 30)
        case .error:
            HStack(alignment: .top, spacing: 8) {
                Image(systemName: "exclamationmark.triangle.fill")
                    .font(.system(size: 12, weight: .semibold))
                    .foregroundStyle(Color.skyCoral)
                    .padding(.top, 1)
                Text(message.text)
                    .font(.system(size: 13))
                    .foregroundStyle(Color.skyText.opacity(0.94))
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(.horizontal, 12)
            .padding(.vertical, 10)
            .background(RoundedRectangle(cornerRadius: 14, style: .continuous).fill(Color.skyCoral.opacity(0.11)))
            .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).stroke(Color.skyCoral.opacity(0.34), lineWidth: 1))
        }
    }
}

struct OrbView: View {
    var size: CGFloat = 22
    var body: some View {
        ZStack {
            Circle()
                .fill(
                    RadialGradient(
                        colors: [Color(hex: 0xA8F2FF), Color(hex: 0x2E9BFF), Color(hex: 0x134E9B)],
                        center: .init(x: 0.35, y: 0.30),
                        startRadius: 0.5,
                        endRadius: size * 0.72
                    )
                )
            Circle()
                .fill(Color.white.opacity(0.75))
                .frame(width: size * 0.16, height: size * 0.16)
                .offset(x: -size * 0.17, y: -size * 0.19)
                .blur(radius: 0.4)
        }
        .frame(width: size, height: size)
        .shadow(color: Color.skyBlue.opacity(0.55), radius: 6, x: 0, y: 2)
    }
}

struct ActivityRow: View {
    let title: String
    var body: some View {
        HStack(spacing: 8) {
            OrbView(size: 18)
            Text(title)
                .font(.system(size: 12, weight: .medium))
                .foregroundStyle(Color.skyMuted)
            TypingDots()
        }
        .padding(.leading, 2)
    }
}

struct TypingDots: View {
    @State private var animate = false
    var body: some View {
        HStack(spacing: 3) {
            ForEach(0..<3, id: \.self) { index in
                Circle()
                    .fill(Color.skyCyan.opacity(0.85))
                    .frame(width: 4.5, height: 4.5)
                    .opacity(animate ? 1.0 : 0.25)
                    .animation(
                        .easeInOut(duration: 0.65).repeatForever(autoreverses: true).delay(Double(index) * 0.16),
                        value: animate
                    )
            }
        }
        .onAppear { animate = true }
    }
}

struct WaveformBars: View {
    let level: Float
    let active: Bool

    var body: some View {
        TimelineView(.animation(minimumInterval: 1.0 / 24.0, paused: !active)) { timeline in
            let time = timeline.date.timeIntervalSinceReferenceDate
            HStack(alignment: .center, spacing: 4) {
                ForEach(0..<11, id: \.self) { index in
                    let phase = time * (2.4 + Double(index) * 0.21) + Double(index) * 0.85
                    let wave = 0.30 + 0.70 * abs(sin(phase))
                    let amplitude = Double(level)
                    let height: CGFloat = active ? CGFloat(3.0 + (amplitude * 14.0 + (amplitude > 0.12 ? 1.5 : 0.0)) * wave) : 2.5
                    Capsule()
                        .fill(active ? Color.skyCyan.opacity(0.38 + 0.5 * amplitude) : Color.skyMuted.opacity(0.28))
                        .frame(width: 3, height: height)
                }
            }
        }
        .frame(height: 18)
    }
}

struct PulseRing: View {
    let active: Bool
    let delay: Double
    @State private var animate = false

    var body: some View {
        Circle()
            .stroke(Color.skyCyan.opacity(0.62), lineWidth: 1.5)
            .frame(width: 84, height: 84)
            .scaleEffect(animate ? 1.72 : 1.0)
            .opacity(active ? (animate ? 0.0 : 0.6) : 0.0)
            .animation(active ? .easeOut(duration: 1.8).repeatForever(autoreverses: false).delay(delay) : .easeOut(duration: 0.2), value: animate)
            .onAppear { animate = active }
            .onChange(of: active) { _, newValue in animate = newValue }
    }
}

struct RoundIconButton: View {
    let systemName: String
    let active: Bool
    let help: String
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Image(systemName: systemName)
                .font(.system(size: 13.5, weight: .semibold))
                .foregroundStyle(active ? Color.skyCyan : Color.skyMuted)
                .frame(width: 36, height: 36)
                .background(Circle().fill(Color.white.opacity(active ? 0.09 : 0.04)))
                .overlay(Circle().stroke(Color.white.opacity(active ? 0.14 : 0.07), lineWidth: 1))
                .contentShape(Circle())
        }
        .buttonStyle(.plain)
        .help(help)
    }
}

// MARK: - Wrapping layout for the suggestion chips

struct FlowLayout: Layout {
    var spacing: CGFloat = 8

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let maxWidth = proposal.width ?? .infinity
        var x: CGFloat = 0
        var y: CGFloat = 0
        var rowHeight: CGFloat = 0
        var widest: CGFloat = 0
        for view in subviews {
            let size = view.sizeThatFits(.unspecified)
            if x > 0 && x + size.width > maxWidth {
                x = 0
                y += rowHeight + spacing
                rowHeight = 0
            }
            x += size.width + spacing
            widest = max(widest, x - spacing)
            rowHeight = max(rowHeight, size.height)
        }
        return CGSize(width: proposal.width ?? widest, height: y + rowHeight)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        var x = bounds.minX
        var y = bounds.minY
        var rowHeight: CGFloat = 0
        for view in subviews {
            let size = view.sizeThatFits(.unspecified)
            if x > bounds.minX && x + size.width > bounds.maxX {
                x = bounds.minX
                y += rowHeight + spacing
                rowHeight = 0
            }
            view.place(at: CGPoint(x: x, y: y), proposal: ProposedViewSize(size))
            x += size.width + spacing
            rowHeight = max(rowHeight, size.height)
        }
    }
}
