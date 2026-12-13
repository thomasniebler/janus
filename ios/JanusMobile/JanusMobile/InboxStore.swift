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
    /// Bumped by `reset()`: a poll that started before it belongs to the previous
    /// account and must not write anything when it completes.
    private var generation = 0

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
        let started = generation
        do {
            let polled = try await client.getInbox()
            guard started == generation else { return }
            guard let current = polled else {
                hasLoaded = true
                return  // HTTP 304: unchanged since the last poll
            }
            let fresh = InboxDiff.newItems(current: current, seen: InboxDiff.loadSeen())
            InboxDiff.saveSeen(current)
            items = current
            hasLoaded = true
            errorMessage = nil
            await notifications.announce(fresh)
            guard started == generation else { return }
            await notifications.sync(openItems: current)
        } catch APIClientError.unauthorized {
            guard started == generation else { return }
            // A revoked device token: drop it, the next poll falls back to the session.
            TokenStore.clear(kind: .device)
            client.resetInboxCache()
        } catch {
            guard started == generation else { return }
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
        generation += 1
        items = []
        hasLoaded = false
        errorMessage = nil
        client.resetInboxCache()
        await notifications.clear()
    }
}
