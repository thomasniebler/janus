import Combine
import Foundation

/// The owner's open inbox, and the one place that decides what gets announced.
@MainActor
final class InboxStore: ObservableObject {
    @Published private(set) var items: [InboxItem] = []
    @Published private(set) var hasLoaded = false
    @Published var errorMessage: String?

    private let client: APIClient
    private let notifications: NotificationService

    init(client: APIClient, notifications: NotificationService) {
        self.client = client
        self.notifications = notifications
    }

    /// Polls the inbox and announces items that appeared since the last poll.
    /// Runs in the foreground on a timer and from the background refresh task.
    func refresh() async {
        guard TokenStore.load(kind: .device) != nil || TokenStore.load(kind: .session) != nil else {
            return
        }
        do {
            guard let current = try await client.getInbox() else {
                hasLoaded = true
                return  // HTTP 304: unchanged since the last poll
            }
            let fresh = InboxDiff.newItems(current: current, seen: InboxDiff.loadSeen())
            InboxDiff.saveSeen(current)
            items = current
            hasLoaded = true
            errorMessage = nil
            await notifications.announce(fresh)
            await notifications.sync(openItems: current)
        } catch APIClientError.unauthorized {
            // A revoked device token: drop it, the next poll falls back to the session.
            TokenStore.clear(kind: .device)
            client.resetInboxCache()
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    func act(on item: InboxItem, action: String) async {
        do {
            try await client.actOnInboxItem(item, action: action)
            items.removeAll { $0.id == item.id }
            await refresh()
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    func reset() async {
        items = []
        hasLoaded = false
        errorMessage = nil
        client.resetInboxCache()
        await notifications.clear()
    }
}
