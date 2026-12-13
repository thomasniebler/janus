import SwiftUI

@main
@MainActor
struct JanusMobileApp: App {
    @Environment(\.scenePhase) private var scenePhase
    private let services = AppServices.shared

    init() {
        services.notifications.configure()
    }

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(services.settings)
                .environmentObject(services.session)
                .environmentObject(services.inbox)
                .environmentObject(services.chat)
                .environmentObject(services.notifications)
                .environmentObject(services.router)
                .task {
                    await services.session.bootstrap()
                }
        }
        .onChange(of: scenePhase) { _, phase in
            if phase == .background {
                BackgroundRefresh.schedule()
            }
        }
        .backgroundTask(.appRefresh(BackgroundRefresh.taskIdentifier)) {
            await BackgroundRefresh.run()
        }
    }
}
