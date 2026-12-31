import AVFoundation
import Foundation

/// Speaks Skydive's replies with the best Brazilian Portuguese voice installed on the Mac.
final class SpeechSpeaker: NSObject, AVSpeechSynthesizerDelegate {
    private let synthesizer = AVSpeechSynthesizer()
    private var completion: (() -> Void)?
    private var generation = 0
    private var isSpeakingFlag = false

    override init() {
        super.init()
        synthesizer.delegate = self
    }

    var isSpeaking: Bool { isSpeakingFlag }

    private static func bestVoice() -> AVSpeechSynthesisVoice? {
        let voices = AVSpeechSynthesisVoice.speechVoices().filter { $0.language.lowercased().hasPrefix("pt-br") || $0.language.lowercased() == "pt_br" }
        let ranked = voices.sorted { lhs, rhs in
            func score(_ voice: AVSpeechSynthesisVoice) -> Int {
                var value = 0
                switch voice.quality {
                case .premium: value += 30
                case .enhanced: value += 20
                default: value += 10
                }
                if voice.name.localizedCaseInsensitiveContains("Luciana") { value += 5 }
                return value
            }
            return score(lhs) > score(rhs)
        }
        return ranked.first ?? AVSpeechSynthesisVoice(language: "pt-BR")
    }

    /// Reads `text` aloud and calls `completion` once (also when the voice is unavailable).
    func speak(_ text: String, completion: @escaping () -> Void) {
        let clean = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !clean.isEmpty else { completion(); return }
        stopCurrent()
        generation &+= 1
        let current = generation
        self.completion = completion
        isSpeakingFlag = true

        let utterance = AVSpeechUtterance(string: clean)
        utterance.voice = Self.bestVoice()
        utterance.rate = AVSpeechUtteranceDefaultSpeechRate * 1.02
        utterance.pitchMultiplier = 1.0
        utterance.volume = 1.0
        occurrence = current
        synthesizer.speak(utterance)

        // Safety net: if the speech system stays silent, do not trap the app in "speaking".
        let estimate = min(45.0, max(1.5, Double(clean.count) / 14.0 + 0.8))
        DispatchQueue.main.asyncAfter(deadline: .now() + estimate) { [weak self] in
            guard let self, self.generation == current, self.isSpeakingFlag else { return }
            self.finish(current)
        }
    }

    private var occurrence = 0

    func stop() {
        generation &+= 1
        completion = nil
        isSpeakingFlag = false
        if synthesizer.isSpeaking || synthesizer.isPaused {
            synthesizer.stopSpeaking(at: .immediate)
        }
    }

    private func stopCurrent() {
        completion = nil
        isSpeakingFlag = false
        if synthesizer.isSpeaking || synthesizer.isPaused {
            synthesizer.stopSpeaking(at: .immediate)
        }
    }

    private func finish(_ id: Int) {
        guard generation == id, isSpeakingFlag else { return }
        isSpeakingFlag = false
        let callback = completion
        completion = nil
        DispatchQueue.main.async { callback?() }
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
        finish(occurrence)
    }

    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didCancel utterance: AVSpeechUtterance) {
        // Only an intentional stop cancels; state was already reset by stop()/stopCurrent().
    }
}
