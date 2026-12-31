import AVFoundation
import Foundation

/// Microphone capture. Produces PCM16 little-endian mono at 24 kHz, the format the
/// realtime transcription endpoint expects, plus a normalized RMS level for the UI and VAD.
final class AudioCapture {
    let queue = DispatchQueue(label: "com.skydive.audio.capture")

    /// Called on `queue` for every converted buffer.
    var onChunk: ((Data, Float) -> Void)?

    private let engine = AVAudioEngine()
    private let target = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 24000, channels: 1, interleaved: true)!
    private var converter: AVAudioConverter?
    private(set) var isRunning = false

    func start() throws {
        guard !isRunning else { return }
        let input = engine.inputNode
        let format = input.outputFormat(forBus: 0)
        guard format.sampleRate > 0, format.channelCount > 0,
              let converter = AVAudioConverter(from: format, to: target) else {
            throw EngineFailure.server("Não encontrei um microfone disponível.")
        }
        converter.sampleRateConverterQuality = AVAudioQuality.medium.rawValue
        self.converter = converter
        input.installTap(onBus: 0, bufferSize: 2048, format: format) { [weak self] buffer, _ in
            self?.handle(buffer)
        }
        engine.prepare()
        do {
            try engine.start()
        } catch {
            input.removeTap(onBus: 0)
            self.converter = nil
            throw EngineFailure.server("Não consegui ligar o microfone: \(error.localizedDescription)")
        }
        isRunning = true
    }

    func stop() {
        guard isRunning else { return }
        isRunning = false
        engine.inputNode.removeTap(onBus: 0)
        engine.stop()
        converter = nil
    }

    /// Runs `block` in order with the audio callbacks. Use this to guard the listener state.
    func sync(_ block: @escaping () -> Void) {
        queue.async(execute: block)
    }

    private func handle(_ buffer: AVAudioPCMBuffer) {
        guard isRunning, let converter else { return }
        let frames = Int(buffer.frameLength)
        guard frames > 0 else { return }

        var rms: Float = 0
        if let channels = buffer.floatChannelData {
            let mono = channels[0]
            var sum: Float = 0
            for i in 0..<frames {
                let value = mono[i]
                sum += value * value
            }
            rms = sqrt(sum / Float(frames))
        }

        let capacity = AVAudioFrameCount(Double(frames) * 24000.0 / buffer.format.sampleRate) + 128
        var collected = Data()
        var supplied = false
        for _ in 0..<4 {
            guard let output = AVAudioPCMBuffer(pcmFormat: target, frameCapacity: capacity) else { break }
            var conversionError: NSError?
            let status = converter.convert(to: output, error: &conversionError) { _, outStatus in
                if supplied {
                    outStatus.pointee = .noDataNow
                    return nil
                }
                supplied = true
                outStatus.pointee = .haveData
                return buffer
            }
            if conversionError != nil { break }
            if output.frameLength > 0, let pointer = output.int16ChannelData?[0] {
                collected.append(Data(bytes: pointer, count: Int(output.frameLength) * MemoryLayout<Int16>.size))
            }
            if status != .haveData { break }
        }
        guard !collected.isEmpty else { return }
        queue.async { [weak self] in self?.onChunk?(collected, rms) }
    }
}
