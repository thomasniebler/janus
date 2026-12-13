import Combine
import Foundation
import UserNotifications

/// The inbox item a tapped notification stands for.
struct OpenedInboxItem: Equatable {
    let kind: String
    let itemId: Int
}

/// Local notifications for new inbox items.
///
/// Nothing is pushed from a server: the app polls its own Janus instance (in
/// the foreground and in iOS background refreshes) and posts the notification
/// on the device, so item titles never pass through a third party.
@MainActor
final class NotificationService: NSObject, ObservableObject, UNUserNotificationCenterDelegate {
    @Published private(set) var isAuthorized = false
    /// Set when the user taps a notification; the UI navigates and clears it.
    @Published var openedItem: OpenedInboxItem?

    private let center = UNUserNotificationCenter.current()

    func configure() {
        center.delegate = self
        Task { await refreshAuthorization() }
    }

    func refreshAuthorization() async {
        let settings = await center.notificationSettings()
        isAuthorized = settings.authorizationStatus == .authorized || settings.authorizationStatus == .provisional
    }

    /// Shows the system permission prompt the first time; later calls only re-read the setting.
    func requestAuthorization() async {
        _ = try? await center.requestAuthorization(options: [.alert, .sound, .badge])
        await refreshAuthorization()
    }

    func announce(_ items: [InboxItem]) async {
        for item in items {
            let content = UNMutableNotificationContent()
            content.title = item.kindLabel
            content.body = item.title
            content.sound = .default
            content.userInfo = ["kind": item.kind, "item_id": item.itemId]
            // The item's key as identifier: announcing it again replaces the notification.
            let request = UNNotificationRequest(identifier: item.id, content: content, trigger: nil)
            try? await center.add(request)
        }
    }

    /// Sets the app icon badge and withdraws notifications of items that are no longer open.
    func sync(openItems: [InboxItem]) async {
        try? await center.setBadgeCount(openItems.count)
        let open = Set(openItems.map(\.id))
        let delivered = await center.deliveredNotifications().map(\.request.identifier)
        center.removeDeliveredNotifications(withIdentifiers: delivered.filter { !open.contains($0) })
    }

    func clear() async {
        try? await center.setBadgeCount(0)
        center.removeAllDeliveredNotifications()
    }

    // MARK: UNUserNotificationCenterDelegate

    nonisolated func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        willPresent notification: UNNotification
    ) async -> UNNotificationPresentationOptions {
        [.banner, .list, .sound]
    }

    nonisolated func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        didReceive response: UNNotificationResponse
    ) async {
        let userInfo = response.notification.request.content.userInfo
        guard let kind = userInfo["kind"] as? String, let itemId = userInfo["item_id"] as? Int else {
            return
        }
        await MainActor.run {
            openedItem = OpenedInboxItem(kind: kind, itemId: itemId)
        }
    }
}
