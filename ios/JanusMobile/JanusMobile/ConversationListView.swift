import SwiftUI

/// The user's conversations, newest first; a row opens one, compose starts a new one.
struct ConversationListView: View {
    @EnvironmentObject private var sessionStore: SessionStore
    @EnvironmentObject private var router: AppRouter
    @State private var conversations: [ConversationSummary] = []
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
            ForEach(conversations) { conversation in
                NavigationLink(value: ChatRoute.conversation(conversation.id)) {
                    ConversationRow(conversation: conversation)
                }
            }
            .onDelete { offsets in
                let doomed = offsets.map { conversations[$0] }
                conversations.remove(atOffsets: offsets)
                Task { await delete(doomed) }
            }
        }
        .overlay {
            if !hasLoaded {
                ProgressView("Loading…")
            } else if conversations.isEmpty && errorMessage == nil {
                ContentUnavailableView(
                    "No conversations yet",
                    systemImage: "bubble.left.and.bubble.right",
                    description: Text("Tap the compose button to ask Janus something.")
                )
            }
        }
        .navigationTitle("Chat")
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                Button {
                    router.openConversation(nil)
                } label: {
                    Image(systemName: "square.and.pencil")
                }
                .accessibilityLabel("Start a new chat")
            }
        }
        .refreshable {
            await load()
        }
        // Reloads whenever the list comes back on screen, so a finished chat shows its title.
        .task(id: router.chatPath.isEmpty) {
            if router.chatPath.isEmpty {
                await load()
            }
        }
    }

    private func load() async {
        do {
            conversations = try await AppServices.shared.client.getConversations()
            errorMessage = nil
        } catch APIClientError.unauthorized {
            sessionStore.sessionExpired()
        } catch {
            errorMessage = error.localizedDescription
        }
        hasLoaded = true
    }

    private func delete(_ doomed: [ConversationSummary]) async {
        for conversation in doomed {
            do {
                try await AppServices.shared.client.deleteConversation(conversation.id)
            } catch {
                errorMessage = error.localizedDescription
            }
        }
        await load()
    }
}

private struct ConversationRow: View {
    let conversation: ConversationSummary

    var body: some View {
        HStack(spacing: 8) {
            if conversation.unread {
                Circle()
                    .fill(Color.accentColor)
                    .frame(width: 8, height: 8)
                    .accessibilityLabel("Unread")
            }
            VStack(alignment: .leading, spacing: 2) {
                Text(verbatim: conversation.title ?? "Untitled conversation")
                    .font(.body)
                    .fontWeight(conversation.unread ? .semibold : .regular)
                    .lineLimit(1)
                HStack(spacing: 4) {
                    if conversation.origin == "janus" {
                        Text("Started by Janus ·")
                    }
                    Text(JanusDate.relative(conversation.updatedAt))
                }
                .font(.caption)
                .foregroundStyle(.secondary)
            }
        }
    }
}
