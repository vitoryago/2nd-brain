import Foundation

// MARK: - Local engine (JSON over 127.0.0.1)

struct EngineStatus: Decodable, Equatable {
    let ok: Bool?
    let provider: String?
    let model: String?
    let fallback_model: String?
    let active_task_id: String?
}

struct TaskEvent: Decodable, Equatable {
    let type: String?
    let message: String?
    let detail: String?
    let elapsed_ms: Double?
}

struct TaskSnapshot: Decodable, Equatable {
    let id: String
    let task: String?
    let mode: String?
    let status: String
    let events: [TaskEvent]?
    let say: String?
    let error: String?
    let pending_reason: String?
    let elapsed_ms: Double?
    let timings: TaskTimings?
    let source: String?
    let model: String?
    let steps: Int?
}

struct TaskTimings: Decodable, Equatable {
    let total_ms: Double?
    let planner_ms: Double?
    let fast_path: Bool?
    let model_calls: Int?
}

struct EngineErrorBody: Decodable {
    let error: String?
}

// MARK: - Conversation

enum ChatRole: String, Equatable {
    case user
    case assistant
    case action
    case info
    case error
}

struct ChatMessage: Identifiable, Equatable {
    let id = UUID()
    let role: ChatRole
    var text: String
    var detail: String?
    var streaming: Bool = false
    var meta: String? = nil
}

enum Phase: Equatable {
    case starting
    case listening
    case transcribing
    case working
    case confirming
    case speaking
    case idle
    case failed
}

struct ConfirmationRequest: Equatable {
    let taskID: String
    let reason: String
}

extension String {
    /// Small helper for the "Você disse" text shown while the transcript is still arriving.
    var trimmedSpeech: String {
        trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
