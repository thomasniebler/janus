import SwiftUI

/// One conversation: its transcript, tool calls, approval requests and the composer.
struct ChatView: View {
    let route: ChatRoute

    @EnvironmentObject private var chatStore: ChatStore
    @State private var inputText = ""

    private var transcript: ChatTranscript { chatStore.transcript }

    private var trimmedInput: String {
        inputText.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    var body: some View {
        VStack(spacing: 0) {
            if let error = transcript.errorMessage {
                HStack {
                    Text(error)
                        .font(.footnote)
                        .foregroundStyle(.red)
                    Spacer()
                    Button("Reconnect") {
                        Task { await chatStore.retry() }
                    }
                    .font(.footnote)
                }
                .padding(.horizontal)
                .padding(.vertical, 6)
                .background(Color.red.opacity(0.08))
            }

            ScrollViewReader { proxy in
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 12) {
                        if chatStore.isLoadingHistory {
                            ProgressView()
                                .frame(maxWidth: .infinity)
                                .padding(.top, 40)
                        } else if transcript.messages.isEmpty {
                            Text("Ask Janus about your schedule, tasks, or inbox.")
                                .font(.subheadline)
                                .foregroundStyle(.secondary)
                                .frame(maxWidth: .infinity, alignment: .center)
                                .padding(.top, 40)
                        }
                        ForEach(transcript.messages) { message in
                            ChatBubble(message: message)
                                .id(message.id)
                        }
                        ForEach(transcript.pendingApprovals) { request in
                            ApprovalCard(request: request) { decision in
                                Task { await chatStore.answer(request, with: decision) }
                            }
                            .id(request.id)
                        }
                        Color.clear
                            .frame(height: 1)
                            .id(Self.bottomAnchor)
                    }
                    .padding()
                }
                .onChange(of: transcript) { _, _ in
                    proxy.scrollTo(Self.bottomAnchor, anchor: .bottom)
                }
            }

            Divider()

            HStack(alignment: .bottom, spacing: 8) {
                TextField("Ask Janus…", text: $inputText, axis: .vertical)
                    .textFieldStyle(.roundedBorder)
                    .lineLimit(1 ... 4)
                    .disabled(transcript.isStreaming)
                if transcript.isStreaming {
                    Button {
                        Task { await chatStore.stop() }
                    } label: {
                        Image(systemName: "stop.circle.fill")
                            .font(.title2)
                    }
                    .accessibilityLabel("Stop the reply")
                } else {
                    Button {
                        let text = trimmedInput
                        inputText = ""
                        Task { await chatStore.send(text) }
                    } label: {
                        Image(systemName: "arrow.up.circle.fill")
                            .font(.title2)
                    }
                    .disabled(trimmedInput.isEmpty || !chatStore.isConnected)
                    .accessibilityLabel("Send message")
                }
            }
            .padding()
        }
        .navigationTitle("Chat")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar(.hidden, for: .tabBar)
        .task(id: route) {
            await chatStore.open(conversationId: route.conversationId)
        }
        .onDisappear {
            chatStore.disconnect()
        }
    }

    private static let bottomAnchor = "chat-bottom"
}

private struct ChatBubble: View {
    let message: ChatMessage

    var body: some View {
        HStack {
            if message.role == .user { Spacer(minLength: 40) }
            VStack(alignment: .leading, spacing: 6) {
                ForEach(message.toolCalls) { call in
                    ToolCallRow(call: call)
                }
                if !message.content.isEmpty || message.toolCalls.isEmpty {
                    Text(Self.rendered(message))
                        .textSelection(.enabled)
                }
            }
            .padding(10)
            .background(message.role == .user ? Color.accentColor : Color(.secondarySystemBackground))
            .foregroundStyle(message.role == .user ? Color.white : Color.primary)
            .clipShape(RoundedRectangle(cornerRadius: 14))
            if message.role == .assistant { Spacer(minLength: 40) }
        }
    }

    /// Replies are Markdown; inline styles are rendered, line breaks kept. The user's own text stays as typed.
    private static func rendered(_ message: ChatMessage) -> AttributedString {
        if message.content.isEmpty {
            return AttributedString("…")
        }
        let options = AttributedString.MarkdownParsingOptions(interpretedSyntax: .inlineOnlyPreservingWhitespace)
        if message.role == .assistant, let parsed = try? AttributedString(markdown: message.content, options: options) {
            return parsed
        }
        return AttributedString(message.content)
    }
}

/// One tool call of a reply: its name, state, and the result on demand.
private struct ToolCallRow: View {
    let call: ToolCall
    @State private var expanded = false

    private var icon: String {
        switch call.phase {
        case "start": return "hourglass"
        case "end": return "checkmark.circle"
        case "blocked": return "hand.raised"
        default: return "exclamationmark.triangle"
        }
    }

    private var stateLabel: String {
        switch call.phase {
        case "start": return "running"
        case "end": return "done"
        case "blocked": return call.approval == "denied" ? "declined" : "blocked"
        default: return "failed"
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Button {
                expanded.toggle()
            } label: {
                Label {
                    Text(verbatim: "\(call.toolName) · \(stateLabel)")
                } icon: {
                    Image(systemName: icon)
                }
                .font(.caption)
            }
            .buttonStyle(.plain)
            .foregroundStyle(.secondary)
            if expanded {
                ForEach(Array((call.args?.lines ?? []).enumerated()), id: \.offset) { _, line in
                    Text(verbatim: line.name.isEmpty ? line.value : "\(line.name): \(line.value)")
                        .font(.caption2.monospaced())
                        .foregroundStyle(.secondary)
                        .lineLimit(4)
                }
                if let preview = call.resultPreview, !preview.isEmpty {
                    // Tool output is untrusted text: shown verbatim, never rendered.
                    Text(verbatim: preview)
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                        .lineLimit(12)
                }
            }
        }
    }
}

/// A paused tool call: what it would do, and the user's three answers.
private struct ApprovalCard: View {
    let request: ApprovalRequest
    let answer: (ApprovalDecision) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Label("Janus asks for approval", systemImage: "lock.shield")
                .font(.caption)
                .foregroundStyle(.secondary)
            Text(verbatim: request.displayName)
                .font(.headline)
            Text(verbatim: "\(request.toolName) · risk: \(request.riskLevel)")
                .font(.caption)
                .foregroundStyle(.secondary)
            if !request.reason.isEmpty {
                Text(verbatim: request.reason)
                    .font(.subheadline)
            }
            ForEach(Array((request.args?.lines ?? []).enumerated()), id: \.offset) { _, line in
                Text(verbatim: line.name.isEmpty ? line.value : "\(line.name): \(line.value)")
                    .font(.caption.monospaced())
                    .lineLimit(6)
            }
            HStack {
                Button("Deny", role: .destructive) { answer(.deny) }
                    .buttonStyle(.bordered)
                Spacer()
                Menu {
                    Button("Always allow in chat") { answer(.always) }
                } label: {
                    Image(systemName: "ellipsis.circle")
                }
                .accessibilityLabel("More approval options")
                Button("Approve") { answer(.approve) }
                    .buttonStyle(.borderedProminent)
            }
        }
        .padding(12)
        .background(Color.orange.opacity(0.12))
        .clipShape(RoundedRectangle(cornerRadius: 14))
        .overlay(
            RoundedRectangle(cornerRadius: 14)
                .stroke(Color.orange.opacity(0.5), lineWidth: 1)
        )
    }
}
