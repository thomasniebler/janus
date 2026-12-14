import Combine
import Foundation

@MainActor
final class SessionStore: ObservableObject {
    private static let lastUsernameKey = "janus.lastUsername"

    @Published private(set) var currentUser: User?
    @Published private(set) var dashboard: DashboardData?
    @Published private(set) var isLoading = false
    @Published var errorMessage: String?

    private let client: APIClient

    init(client: APIClient) {
        self.client = client
    }

    func bootstrap() async {
        guard TokenStore.load(kind: .session) != nil else {
            currentUser = nil
            return
        }
        do {
            try await adopt(client.getCurrentUser())
        } catch APIClientError.unauthorized {
            sessionExpired()
        } catch {
            // A connectivity or configuration problem, unlike a plain expired
            // session, is shown on the login screen so a wrong URL is diagnosable.
            currentUser = nil
            errorMessage = error.localizedDescription
        }
    }

    func login(username: String, password: String) async {
        isLoading = true
        errorMessage = nil
        defer { isLoading = false }

        do {
            try await client.login(username: username, password: password)
            try await adopt(client.getCurrentUser())
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    func logout() async {
        do {
            try await client.logout()
        } catch {
            errorMessage = error.localizedDescription
        }
        forgetEverything()
    }

    func refreshDashboard() async {
        guard currentUser != nil else { return }
        isLoading = true
        errorMessage = nil
        defer { isLoading = false }

        do {
            dashboard = try await client.getDashboard()
        } catch APIClientError.unauthorized {
            sessionExpired()
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    /// The session JWT is no longer accepted: back to the login screen. The
    /// device token stays, so the inbox keeps refreshing in the background.
    func sessionExpired() {
        TokenStore.clear(kind: .session)
        currentUser = nil
        dashboard = nil
    }

    func resetSessionForBaseURLChange() {
        errorMessage = nil
        forgetEverything()
    }

    private func adopt(_ user: User) async {
        let defaults = UserDefaults.standard
        if defaults.string(forKey: Self.lastUsernameKey) != user.username {
            // Another account signed in on this device: its inbox must not use the previous one's token.
            TokenStore.clear(kind: .device)
            InboxDiff.clearSeen()
            defaults.set(user.username, forKey: Self.lastUsernameKey)
        }
        currentUser = user
        await client.ensureDeviceToken()
        await refreshDashboard()
    }

    private func forgetEverything() {
        currentUser = nil
        dashboard = nil
        client.clearSession()
        InboxDiff.clearSeen()
        UserDefaults.standard.removeObject(forKey: Self.lastUsernameKey)
    }
}
