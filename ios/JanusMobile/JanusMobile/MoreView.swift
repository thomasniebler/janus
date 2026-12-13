import SwiftUI
import UIKit

/// Skills, notification status, the server URL and sign-out.
struct MoreView: View {
    @EnvironmentObject private var sessionStore: SessionStore
    @EnvironmentObject private var settings: AppSettings
    @EnvironmentObject private var notifications: NotificationService
    @State private var showingServer = false

    var body: some View {
        List {
            Section {
                NavigationLink {
                    SkillsView()
                } label: {
                    Label("Skills", systemImage: "wand.and.stars")
                }
            }

            Section {
                if notifications.isAuthorized {
                    Label("Notifications are on", systemImage: "bell.badge")
                } else {
                    Button {
                        Task { await enableNotifications() }
                    } label: {
                        Label("Turn on notifications", systemImage: "bell.slash")
                    }
                }
            } header: {
                Text("Notifications")
            } footer: {
                Text(
                    "Janus checks your inbox while the app is open and when iOS grants it a background "
                        + "refresh, usually a few times a day. Notifications are created on this device; "
                        + "nothing is sent through a push service."
                )
            }

            Section("Server") {
                Button {
                    showingServer = true
                } label: {
                    LabeledContent("URL", value: settings.apiBaseURL)
                }
                if let user = sessionStore.currentUser {
                    LabeledContent("Signed in as", value: user.username)
                }
            }

            Section {
                Button("Sign Out", role: .destructive) {
                    Task { await sessionStore.logout() }
                }
            }
        }
        .navigationTitle("More")
        .sheet(isPresented: $showingServer) {
            ServerSettingsView()
        }
        .task {
            await notifications.refreshAuthorization()
        }
    }

    /// Asks for permission; once the user has refused, only the system settings can change it.
    private func enableNotifications() async {
        await notifications.requestAuthorization()
        if !notifications.isAuthorized, let url = URL(string: UIApplication.openSettingsURLString) {
            _ = await UIApplication.shared.open(url)
        }
    }
}

/// The user's skill library and the routines Janus suggests turning into skills (read-only).
struct SkillsView: View {
    @State private var skills: [Skill] = []
    @State private var suggestions: [SkillSuggestion] = []
    @State private var hasLoaded = false
    @State private var errorMessage: String?

    var body: some View {
        List {
            if let errorMessage {
                Section {
                    Text(errorMessage)
                        .foregroundStyle(.red)
                }
            }
            if !suggestions.isEmpty {
                Section {
                    ForEach(suggestions) { suggestion in
                        VStack(alignment: .leading, spacing: 4) {
                            Text(verbatim: suggestion.intent ?? suggestion.tools.joined(separator: " → "))
                                .font(.subheadline)
                            Text(verbatim: "Seen in \(suggestion.turns) chats · \(suggestion.tools.count) steps")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                        .swipeActions(edge: .trailing) {
                            Button("Dismiss", role: .destructive) {
                                Task { await dismiss(suggestion) }
                            }
                        }
                    }
                } header: {
                    Text("Suggested")
                } footer: {
                    Text("Turn a suggestion into a skill in the web app.")
                }
            }
            Section("Library") {
                ForEach(skills) { skill in
                    NavigationLink(value: skill) {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(verbatim: skill.name)
                                .font(.body)
                            Text(verbatim: skill.description)
                                .font(.caption)
                                .foregroundStyle(.secondary)
                                .lineLimit(2)
                        }
                    }
                }
            }
        }
        .overlay {
            if !hasLoaded {
                ProgressView("Loading…")
            } else if skills.isEmpty && suggestions.isEmpty && errorMessage == nil {
                ContentUnavailableView("No skills yet", systemImage: "wand.and.stars")
            }
        }
        .navigationTitle("Skills")
        .navigationDestination(for: Skill.self) { skill in
            SkillDetailView(skill: skill)
        }
        .refreshable {
            await load()
        }
        .task {
            await load()
        }
    }

    private func load() async {
        let client = AppServices.shared.client
        do {
            skills = try await client.getSkills()
            // Suggestions are an extra: a failure there must not hide the library.
            suggestions = (try? await client.getSkillSuggestions()) ?? []
            errorMessage = nil
        } catch {
            errorMessage = error.localizedDescription
        }
        hasLoaded = true
    }

    private func dismiss(_ suggestion: SkillSuggestion) async {
        do {
            try await AppServices.shared.client.dismissSkillSuggestion(suggestion.key)
            suggestions.removeAll { $0.key == suggestion.key }
        } catch {
            errorMessage = error.localizedDescription
        }
    }
}

private struct SkillDetailView: View {
    let skill: Skill
    @State private var detail: SkillDetail?
    @State private var errorMessage: String?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                Text(verbatim: skill.description)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                if let errorMessage {
                    Text(errorMessage)
                        .foregroundStyle(.red)
                }
                if let detail {
                    Text(verbatim: detail.content)
                        .font(.callout.monospaced())
                        .textSelection(.enabled)
                } else if errorMessage == nil {
                    ProgressView()
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding()
        }
        .navigationTitle(skill.name)
        .navigationBarTitleDisplayMode(.inline)
        .task {
            do {
                detail = try await AppServices.shared.client.getSkill(skill.id)
            } catch {
                errorMessage = error.localizedDescription
            }
        }
    }
}
