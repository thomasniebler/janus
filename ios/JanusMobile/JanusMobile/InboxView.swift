import SwiftUI

/// What waits for the owner: conversations Janus started, suggestions and proposals.
struct InboxView: View {
    @EnvironmentObject private var inboxStore: InboxStore
    @EnvironmentObject private var router: AppRouter

    var body: some View {
        List {
            if let error = inboxStore.errorMessage {
                Section {
                    Text(error)
                        .foregroundStyle(.red)
                }
            }
            ForEach(inboxStore.items) { item in
                InboxRow(item: item)
                    .contentShape(Rectangle())
                    .onTapGesture {
                        if item.kind == "conversation" {
                            router.openConversation(item.itemId)
                        }
                    }
                    .swipeActions(edge: .trailing) {
                        ForEach(item.actions, id: \.self) { action in
                            Button(Self.label(for: action)) {
                                Task { await inboxStore.act(on: item, action: action) }
                            }
                            .tint(action == "dismiss" ? .red : .blue)
                        }
                    }
            }
        }
        .overlay {
            if !inboxStore.hasLoaded {
                ProgressView("Loading…")
            } else if inboxStore.items.isEmpty && inboxStore.errorMessage == nil {
                ContentUnavailableView(
                    "Nothing is waiting",
                    systemImage: "tray",
                    description: Text("New suggestions and messages from Janus show up here.")
                )
            }
        }
        .navigationTitle("Inbox")
        .refreshable {
            await inboxStore.refresh()
        }
    }

    private static func label(for action: String) -> String {
        switch action {
        case "mark_read": return "Mark Read"
        case "dismiss": return "Dismiss"
        default: return action
        }
    }
}

private struct InboxRow: View {
    let item: InboxItem

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(item.kindLabel)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                Spacer()
                Text(JanusDate.relative(item.createdAt))
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            // Titles and summaries come from outside content: plain text only.
            Text(verbatim: item.title)
                .font(.headline)
            if !item.summary.isEmpty {
                Text(verbatim: item.summary)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .lineLimit(3)
            }
            if item.risk == "needs_web" {
                Label("Review in the web app", systemImage: "desktopcomputer")
                    .font(.caption)
                    .foregroundStyle(.orange)
            } else if item.kind == "conversation" {
                Label("Tap to open", systemImage: "bubble.left")
                    .font(.caption)
                    .foregroundStyle(.tint)
            }
        }
        .padding(.vertical, 2)
    }
}
