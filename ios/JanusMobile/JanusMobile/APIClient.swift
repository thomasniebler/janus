import Foundation
import UIKit

enum APIClientError: Error, LocalizedError {
    case invalidBaseURL
    case invalidResponse
    case unauthorized
    case server(String)

    var errorDescription: String? {
        switch self {
        case .invalidBaseURL:
            return "Set a valid Janus API URL in Settings."
        case .invalidResponse:
            return "The Janus server returned an invalid response."
        case .unauthorized:
            return "Authentication failed."
        case let .server(message):
            return message
        }
    }
}

/// REST access to one Janus instance.
///
/// The session never stores cookies: every call carries the login JWT as
/// `Authorization: Bearer`, so the backend's CSRF check for cookie sessions
/// does not apply. Inbox calls prefer the device token (see `TokenStore`).
@MainActor
final class APIClient {
    private enum Auth {
        case none
        case session
        /// The device token when there is one, else the session JWT.
        case inbox
    }

    private let baseURL: () -> String?
    private let session: URLSession
    private var inboxETag: String?

    /// `baseURL` returns the normalized API base URL, or `nil` while none is configured.
    init(baseURL: @escaping () -> String?, session: URLSession = APIClient.makeSession()) {
        self.baseURL = baseURL
        self.session = session
    }

    nonisolated static func makeSession() -> URLSession {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.httpCookieStorage = nil
        configuration.httpShouldSetCookies = false
        configuration.httpCookieAcceptPolicy = .never
        configuration.timeoutIntervalForRequest = 30
        return URLSession(configuration: configuration)
    }

    // MARK: Session

    func login(username: String, password: String) async throws {
        let payload = LoginRequest(username: username, password: password)
        let response: LoginResponse = try await post("/api/auth/login", body: payload, auth: .none)
        TokenStore.save(response.accessToken)
    }

    func getCurrentUser() async throws -> User {
        try await get("/api/auth/me")
    }

    func logout() async throws {
        if let tokenId = TokenStore.deviceTokenId {
            _ = try? await send("/api/inbox/tokens/\(tokenId)", method: "DELETE", auth: .session)
        }
        _ = try await send("/api/auth/logout", method: "POST", auth: .session)
    }

    func clearSession() {
        TokenStore.clearAll()
        inboxETag = nil
    }

    /// Creates this device's inbox token once per sign-in; a failure only costs background polling.
    func ensureDeviceToken() async {
        guard TokenStore.load(kind: .device) == nil else { return }
        let request = DeviceTokenRequest(name: String("Janus iOS: \(UIDevice.current.name)".prefix(80)))
        guard let created: DeviceTokenCreated = try? await post("/api/inbox/tokens", body: request) else { return }
        TokenStore.save(created.token, kind: .device)
        TokenStore.deviceTokenId = created.id
    }

    // MARK: Read models

    func getDashboard() async throws -> DashboardData {
        try await get("/api/dashboard/")
    }

    func getConversations() async throws -> [ConversationSummary] {
        try await get("/api/conversations/")
    }

    /// Loads a conversation; the server marks one Janus started as read.
    func getConversation(_ id: Int) async throws -> ConversationDetail {
        try await get("/api/conversations/\(id)")
    }

    func deleteConversation(_ id: Int) async throws {
        _ = try await send("/api/conversations/\(id)", method: "DELETE", auth: .session)
    }

    func getTasks() async throws -> [RuntimeTask] {
        let page: RuntimeTaskPage = try await get("/api/runtime/tasks/?limit=50")
        return page.items
    }

    func getTaskDetail(_ task: RuntimeTask) async throws -> RuntimeTaskDetail {
        try await get("/api/runtime/tasks/\(task.detailPath)")
    }

    func getSkills() async throws -> [Skill] {
        try await get("/api/skills")
    }

    func getSkill(_ id: Int) async throws -> SkillDetail {
        try await get("/api/skills/\(id)")
    }

    func getSkillSuggestions() async throws -> [SkillSuggestion] {
        try await get("/api/skills/suggestions")
    }

    func dismissSkillSuggestion(_ key: String) async throws {
        let body = try JSONEncoder().encode(SkillSuggestionDismiss(key: key))
        _ = try await send("/api/skills/suggestions/dismiss", method: "POST", body: body, auth: .session)
    }

    // MARK: Inbox

    /// The open inbox, or `nil` when it has not changed since the last call (HTTP 304).
    func getInbox() async throws -> [InboxItem]? {
        var headers: [String: String] = [:]
        if let inboxETag {
            headers["If-None-Match"] = inboxETag
        }
        let (data, response) = try await send("/api/inbox", method: "GET", headers: headers, auth: .inbox)
        if response.statusCode == 304 {
            return nil
        }
        inboxETag = response.value(forHTTPHeaderField: "ETag")
        return try JSONDecoder().decode(InboxResponse.self, from: data).items
    }

    /// Forgets the cached ETag so the next `getInbox()` returns the list even when it is unchanged.
    func resetInboxCache() {
        inboxETag = nil
    }

    func actOnInboxItem(_ item: InboxItem, action: String) async throws {
        _ = try await send("/api/inbox/\(item.kind)/\(item.itemId)/\(action)", method: "POST", auth: .inbox)
        inboxETag = nil
    }

    // MARK: Transport

    private func get<T: Decodable>(_ path: String) async throws -> T {
        let (data, _) = try await send(path, method: "GET", auth: .session)
        return try decode(data)
    }

    private func post<T: Decodable, Body: Encodable>(
        _ path: String, body: Body, auth: Auth = .session
    ) async throws -> T {
        let (data, _) = try await send(path, method: "POST", body: JSONEncoder().encode(body), auth: auth)
        return try decode(data)
    }

    private func decode<T: Decodable>(_ data: Data) throws -> T {
        do {
            return try JSONDecoder().decode(T.self, from: data)
        } catch {
            throw APIClientError.invalidResponse
        }
    }

    private func token(for auth: Auth) -> String? {
        switch auth {
        case .none:
            return nil
        case .session:
            return TokenStore.load(kind: .session)
        case .inbox:
            return TokenStore.load(kind: .device) ?? TokenStore.load(kind: .session)
        }
    }

    @discardableResult
    private func send(
        _ path: String,
        method: String,
        body: Data? = nil,
        headers: [String: String] = [:],
        auth: Auth
    ) async throws -> (Data, HTTPURLResponse) {
        guard let base = baseURL(), let url = URL(string: base + path) else {
            throw APIClientError.invalidBaseURL
        }

        var request = URLRequest(url: url)
        request.httpMethod = method
        request.httpBody = body
        if body != nil {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        for (name, value) in headers {
            request.setValue(value, forHTTPHeaderField: name)
        }
        if let token = token(for: auth) {
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }

        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else {
            throw APIClientError.invalidResponse
        }
        if http.statusCode == 401 {
            throw APIClientError.unauthorized
        }
        guard (200 ... 299).contains(http.statusCode) || http.statusCode == 304 else {
            throw APIClientError.server(Self.errorMessage(from: data, status: http.statusCode))
        }
        return (data, http)
    }

    /// FastAPI errors are `{"detail": "..."}`; anything else is reported by status only.
    nonisolated static func errorMessage(from data: Data, status: Int) -> String {
        struct Detail: Decodable { let detail: String }
        if let detail = try? JSONDecoder().decode(Detail.self, from: data) {
            return detail.detail
        }
        return "The server returned an error (HTTP \(status)). Please try again."
    }
}
