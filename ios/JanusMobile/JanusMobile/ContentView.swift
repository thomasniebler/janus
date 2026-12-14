import SwiftUI

struct ContentView: View {
    @Environment(\.scenePhase) private var scenePhase
    @EnvironmentObject private var sessionStore: SessionStore
    @EnvironmentObject private var inboxStore: InboxStore
    @EnvironmentObject private var notifications: NotificationService
    @EnvironmentObject private var router: AppRouter

    private var isSignedIn: Bool { sessionStore.currentUser != nil }

    var body: some View {
        Group {
            if isSignedIn {
                MainTabs()
            } else {
                LoginView()
            }
        }
        .onChange(of: isSignedIn) { _, signedIn in
            Task {
                if signedIn {
                    await notifications.requestAuthorization()
                } else {
                    // Nothing of one account may be visible after it signed out.
                    await AppServices.shared.resetAccountState()
                }
            }
        }
        .onChange(of: notifications.openedItem) { _, opened in
            guard let opened else { return }
            notifications.openedItem = nil
            if opened.kind == "conversation" {
                router.openConversation(opened.itemId)
            } else {
                router.tab = .inbox
            }
        }
        // Foreground polling: the inbox stays current while the app is open.
        .task(id: PollKey(signedIn: isSignedIn, active: scenePhase == .active)) {
            guard isSignedIn, scenePhase == .active else { return }
            while !Task.isCancelled {
                await inboxStore.refresh()
                try? await Task.sleep(for: .seconds(60))
            }
        }
    }

    private struct PollKey: Equatable {
        let signedIn: Bool
        let active: Bool
    }
}

private struct MainTabs: View {
    @EnvironmentObject private var inboxStore: InboxStore
    @EnvironmentObject private var router: AppRouter

    var body: some View {
        TabView(selection: $router.tab) {
            NavigationStack { InboxView() }
                .tabItem { Label("Inbox", systemImage: "tray.full") }
                .badge(inboxStore.items.count)
                .tag(AppTab.inbox)
            NavigationStack(path: $router.chatPath) {
                ConversationListView()
                    .navigationDestination(for: ChatRoute.self) { route in
                        ChatView(route: route)
                    }
            }
            .tabItem { Label("Chat", systemImage: "bubble.left.and.bubble.right") }
            .tag(AppTab.chat)
            NavigationStack { DashboardView() }
                .tabItem { Label("Today", systemImage: "calendar") }
                .tag(AppTab.today)
            NavigationStack { TasksView() }
                .tabItem { Label("Tasks", systemImage: "checklist") }
                .tag(AppTab.tasks)
            NavigationStack { MoreView() }
                .tabItem { Label("More", systemImage: "ellipsis.circle") }
                .tag(AppTab.more)
        }
    }
}

private struct LoginView: View {
    @EnvironmentObject private var sessionStore: SessionStore
    @State private var username = ""
    @State private var password = ""
    @State private var showingSettings = false

    var body: some View {
        NavigationStack {
            Form {
                Section("Sign In") {
                    TextField("Username", text: $username)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .textContentType(.username)
                    SecureField("Password", text: $password)
                        .textContentType(.password)
                    Button("Sign In") {
                        Task {
                            await sessionStore.login(username: username, password: password)
                        }
                    }
                    .disabled(sessionStore.isLoading || username.isEmpty || password.isEmpty)
                }

                if let error = sessionStore.errorMessage {
                    Section("Error") {
                        Text(error)
                            .foregroundStyle(.red)
                    }
                }
            }
            .navigationTitle("Janus")
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("Server") {
                        showingSettings = true
                    }
                    .accessibilityLabel("Set the Janus server URL")
                }
            }
            .sheet(isPresented: $showingSettings) {
                ServerSettingsView()
            }
        }
    }
}

/// The one setting the app needs before sign-in: which Janus instance to talk to.
struct ServerSettingsView: View {
    @Environment(\.dismiss) private var dismiss
    @EnvironmentObject private var settings: AppSettings
    @EnvironmentObject private var sessionStore: SessionStore
    @State private var apiURL = ""

    private var trimmedApiURL: String {
        apiURL.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("https://janus.example.com", text: $apiURL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .keyboardType(.URL)
                } header: {
                    Text("Janus API URL")
                } footer: {
                    Text("Use https:// for a remote server. Saving a new URL signs you out.")
                }
            }
            .navigationTitle("Server")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") {
                        dismiss()
                    }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") {
                        if trimmedApiURL != settings.apiBaseURL {
                            settings.apiBaseURL = trimmedApiURL
                            sessionStore.resetSessionForBaseURLChange()
                        }
                        dismiss()
                    }
                    .disabled(!AppSettings.isValidBaseURL(trimmedApiURL))
                }
            }
            .onAppear {
                apiURL = settings.apiBaseURL
            }
        }
    }
}
