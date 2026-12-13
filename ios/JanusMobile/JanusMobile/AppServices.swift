import BackgroundTasks
import Combine
import Foundation

/// The tabs of the signed-in app.
enum AppTab: Hashable {
    case inbox
    case chat
    case today
    case tasks
    case more
}

/// A screen pushed on the chat tab.
enum ChatRoute: Hashable {
    case conversation(Int)
    /// A new conversation; the id only tells two of them apart.
    case new(UUID)

    var conversationId: Int? {
        if case let .conversation(id) = self {
            return id
        }
        return nil
    }
}

/// Where the app is, so a notification tap or an inbox row can navigate.
@MainActor
final class AppRouter: ObservableObject {
    @Published var tab: AppTab = .inbox
    @Published var chatPath: [ChatRoute] = []

    func openConversation(_ id: Int?) {
        tab = .chat
        chatPath = [id.map(ChatRoute.conversation) ?? .new(UUID())]
    }

    func reset() {
        tab = .inbox
        chatPath = []
    }
}

/// The app's long-lived objects. One instance, so the background refresh task
/// reaches the same client and stores as the UI.
@MainActor
final class AppServices {
    static let shared = AppServices()

    let settings = AppSettings()
    let client: APIClient
    let notifications = NotificationService()
    let session: SessionStore
    let inbox: InboxStore
    let chat: ChatStore
    let router = AppRouter()

    private init() {
        client = APIClient(baseURL: { BaseURL.stored() })
        session = SessionStore(client: client)
        inbox = InboxStore(client: client, notifications: notifications)
        chat = ChatStore(client: client)
    }

    /// Drops everything that belongs to the signed-in account.
    func resetAccountState() async {
        chat.reset()
        router.reset()
        await inbox.reset()
    }
}

/// The periodic inbox poll iOS runs while the app is not open.
///
/// iOS decides when, and how often, a refresh actually runs: usually a few
/// times a day for an app that is opened regularly, never right after the
/// user force-quits it. This is polling, not push.
enum BackgroundRefresh {
    static let taskIdentifier = "dev.janus.mobile.inbox-refresh"
    static let minimumInterval: TimeInterval = 15 * 60

    static func schedule() {
        let request = BGAppRefreshTaskRequest(identifier: taskIdentifier)
        request.earliestBeginDate = Date(timeIntervalSinceNow: minimumInterval)
        try? BGTaskScheduler.shared.submit(request)
    }

    @MainActor
    static func run() async {
        schedule()  // each run books the next one
        await AppServices.shared.inbox.refresh()
    }
}
