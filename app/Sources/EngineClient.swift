import Foundation

// MARK: - HTTP client for the local Skydive engine

enum EngineFailure: LocalizedError {
    case offline
    case server(String)

    var errorDescription: String? {
        switch self {
        case .offline:
            return "Não consegui falar com o motor do Skydive. Ele ainda está abrindo?"
        case .server(let message):
            return message
        }
    }
}

final class EngineClient {
    let baseURL: URL
    private let session: URLSession

    init(baseURL: URL = URL(string: "http://127.0.0.1:8787")!) {
        self.baseURL = baseURL
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 12
        config.timeoutIntervalForResource = 30
        config.waitsForConnectivity = false
        self.session = URLSession(configuration: config)
    }

    private func request(_ path: String, method: String = "GET", body: [String: Any]? = nil) async throws -> Data {
        var req = URLRequest(url: baseURL.appendingPathComponent(path))
        req.httpMethod = method
        req.setValue("application/json", forHTTPHeaderField: "Accept")
        if let body {
            req.httpBody = try JSONSerialization.data(withJSONObject: body)
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: req)
        } catch {
            throw EngineFailure.offline
        }
        guard let http = response as? HTTPURLResponse else { throw EngineFailure.offline }
        guard (200..<300).contains(http.statusCode) else {
            if let parsed = try? JSONDecoder().decode(EngineErrorBody.self, from: data), let message = parsed.error {
                throw EngineFailure.server(message)
            }
            throw EngineFailure.server("O motor respondeu com um erro (\(http.statusCode)).")
        }
        return data
    }

    func status() async throws -> EngineStatus {
        let data = try await request("api/status")
        return try JSONDecoder().decode(EngineStatus.self, from: data)
    }

    func submit(task: String, mode: String, context: String = "") async throws -> TaskSnapshot {
        var body: [String: Any] = ["task": task, "mode": mode]
        if !context.isEmpty { body["context"] = context }
        let data = try await request("api/tasks", method: "POST", body: body)
        return try JSONDecoder().decode(TaskSnapshot.self, from: data)
    }

    func task(id: String) async throws -> TaskSnapshot {
        let data = try await request("api/tasks/\(id)")
        return try JSONDecoder().decode(TaskSnapshot.self, from: data)
    }

    func confirm(id: String, approve: Bool) async throws -> TaskSnapshot {
        let data = try await request("api/tasks/\(id)/confirm", method: "POST", body: ["approve": approve])
        return try JSONDecoder().decode(TaskSnapshot.self, from: data)
    }

    func stop(id: String) async throws -> TaskSnapshot {
        let data = try await request("api/tasks/\(id)/stop", method: "POST", body: [:])
        return try JSONDecoder().decode(TaskSnapshot.self, from: data)
    }
}

// MARK: - Local configuration (never inside the project)

enum LocalConfig {
    /// Keys live outside the repository: either the process environment or files in
    /// ~/.config/skydive (for example `openai_key`). Nothing here writes or logs a key.
    static var directory: URL {
        if let custom = ProcessInfo.processInfo.environment["SKYDIVE_CONFIG_DIR"], !custom.isEmpty {
            return URL(fileURLWithPath: custom)
        }
        return FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".config/skydive", isDirectory: true)
    }

    static func key(named name: String, environment: String, fileName: String) -> String? {
        if let value = ProcessInfo.processInfo.environment[environment]?.trimmingCharacters(in: .whitespacesAndNewlines), !value.isEmpty {
            return value
        }
        let url = directory.appendingPathComponent(fileName)
        guard let raw = try? String(contentsOf: url, encoding: .utf8) else { return nil }
        let value = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        return value.isEmpty ? nil : value
    }

    static var openAIKey: String? { key(named: "openai", environment: "OPENAI_API_KEY", fileName: "openai_key") }
    static var openRouterKey: String? { key(named: "openrouter", environment: "OPENROUTER_API_KEY", fileName: "openrouter_key") }
    static var anthropicKey: String? { key(named: "anthropic", environment: "ANTHROPIC_API_KEY", fileName: "anthropic_key") }

    static var transcriptionModel: String {
        let value = (ProcessInfo.processInfo.environment["SKYDIVE_TRANSCRIBE_MODEL"] ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        return value.isEmpty ? "gpt-live-transcribe" : value
    }

    static var transcriptionPrompt: String {
        let value = (ProcessInfo.processInfo.environment["SKYDIVE_TRANSCRIBE_PROMPT"] ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if !value.isEmpty { return value }
        return "Skydive, Spotify, WhatsApp, Chrome, ChatGPT, Safari, Visual Studio Code, Telegram, Notion, Slack, Finder"
    }

    static var engineURL: URL {
        let port = ProcessInfo.processInfo.environment["SKYDIVE_PORT"] ?? "8787"
        return URL(string: "http://127.0.0.1:\(port)")!
    }
}

// MARK: - Starting and keeping the local engine alive

final class EngineSupervisor {
    private var process: Process?
    private(set) var launchedByApp = false

    /// Folder that holds the Python engine (with .venv and src/skydive).
    static func engineHome() -> URL? {
        let fm = FileManager.default
        var candidates: [URL] = []
        if let explicit = ProcessInfo.processInfo.environment["SKYDIVE_HOME"], !explicit.isEmpty {
            candidates.append(URL(fileURLWithPath: explicit))
        }
        // The app normally lives at <repo>/app/Skydive.app.
        let bundle = Bundle.main.bundleURL
        candidates.append(bundle.deletingLastPathComponent().deletingLastPathComponent())
        candidates.append(URL(fileURLWithPath: fm.currentDirectoryPath))
        let home = fm.homeDirectoryForCurrentUser
        candidates.append(home.appendingPathComponent("skydive"))
        candidates.append(home.appendingPathComponent("Skydive"))
        for folder in candidates {
            let venvBinary = folder.appendingPathComponent(".venv/bin/skydive")
            if fm.isExecutableFile(atPath: venvBinary.path) { return folder }
        }
        return nil
    }

    private func engineEnvironment(home: URL) -> [String: String] {
        var env = ProcessInfo.processInfo.environment
        env["PYTHONUNBUFFERED"] = "1"
        env["SKYDIVE_HOST"] = "127.0.0.1"
        env["SKYDIVE_PORT"] = LocalConfig.engineURL.port.map(String.init) ?? "8787"
        if let value = LocalConfig.openRouterKey { env["OPENROUTER_API_KEY"] = value }
        if let value = LocalConfig.openAIKey { env["OPENAI_API_KEY"] = value }
        if let value = LocalConfig.anthropicKey { env["ANTHROPIC_API_KEY"] = value }
        // The voice assistant must keep its promise even if the person idly moves the mouse while
        // listening. Risky actions still need confirmation; cursor-move takeover stays opt-in.
        if env["SKYDIVE_TAKEOVER"] == nil { env["SKYDIVE_TAKEOVER"] = "off" }
        if env["SKYDIVE_PROVIDER"] == nil || env["SKYDIVE_PROVIDER"]!.isEmpty {
            if env["OPENROUTER_API_KEY"] != nil { env["SKYDIVE_PROVIDER"] = "openrouter" }
            else if env["OPENAI_API_KEY"] != nil { env["SKYDIVE_PROVIDER"] = "openai" }
        }
        return env
    }

    private func launch() throws {
        guard let home = Self.engineHome() else {
            throw EngineFailure.server("Não encontrei o motor do Skydive nesta máquina. Abra o app de dentro da pasta do projeto ou defina SKYDIVE_HOME.")
        }
        let fm = FileManager.default
        let binary = home.appendingPathComponent(".venv/bin/skydive")
        guard fm.isExecutableFile(atPath: binary.path) else {
            throw EngineFailure.server("O motor do Skydive ainda não foi preparado nesta máquina.")
        }
        let process = Process()
        process.executableURL = binary
        process.arguments = ["serve"]
        process.currentDirectoryURL = home
        process.environment = engineEnvironment(home: home)
        let logs = fm.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/Skydive", isDirectory: true)
        try? fm.createDirectory(at: logs, withIntermediateDirectories: true)
        let logURL = logs.appendingPathComponent("engine.log")
        if !fm.fileExists(atPath: logURL.path) { fm.createFile(atPath: logURL.path, contents: nil) }
        if let handle = try? FileHandle(forWritingTo: logURL) {
            handle.seekToEndOfFile()
            process.standardOutput = handle
            process.standardError = handle
            process.standardInput = FileHandle.nullDevice
        }
        try process.run()
        self.process = process
        self.launchedByApp = true
    }

    /// Returns the engine status, starting the local Python engine when it is not running yet.
    func ensureRunning(client: EngineClient) async -> Result<EngineStatus, EngineFailure> {
        if let status = try? await client.status(), status.ok == true {
            return .success(status)
        }
        if process == nil || process?.isRunning != true {
            do { try launch() } catch let failure as EngineFailure { return .failure(failure) } catch {
                return .failure(.server("Não consegui abrir o motor do Skydive: \(error.localizedDescription)"))
            }
        }
        for _ in 0..<50 {
            try? await Task.sleep(nanoseconds: 400_000_000)
            if let process, !process.isRunning {
                return .failure(.server("O motor do Skydive fechou ao abrir. Veja o registro em ~/Library/Logs/Skydive/engine.log."))
            }
            if let status = try? await client.status(), status.ok == true {
                return .success(status)
            }
        }
        return .failure(.server("O motor do Skydive demorou para responder. Tente de novo em alguns segundos."))
    }

    func stopIfOwned() {
        guard launchedByApp, let process, process.isRunning else { return }
        process.terminate()
        self.process = nil
    }
}
