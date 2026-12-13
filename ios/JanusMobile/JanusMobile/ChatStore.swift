import Combine
import Foundation

/// Drives one conversation over `/ws/chat`.
///
/// The socket streams the frames `ChatFrame` parses; `ChatTranscript` holds
/// what they add up to. A stored conversation is loaded over REST first,
/// because the socket only streams new turns.
@MainActor
final class ChatStore: ObservableObject {
    @Published private(set) var transcript = ChatTranscript()
    @Published private(set) var isLoadingHistory = false
    @Published private(set) var isConnected = false

    private let client: APIClient
    /// The stored conversation this screen is for, until its history has loaded.
    /// While it is set, connecting would start a new conversation instead.
    private var pendingHistoryId: Int?
    private var task: URLSessionWebSocketTask? {
        didSet { isConnected = task != nil }
    }
    private var receiveTask: Task<Void, Never>?

    init(client: APIClient) {
        self.client = client
    }

    /// Shows `conversationId` (or an empty new conversation) and connects its socket.
    func open(conversationId: Int?) async {
        disconnect()
        transcript = ChatTranscript()
        isLoadingHistory = false
        pendingHistoryId = conversationId
        await loadPendingHistoryAndConnect()
    }

    /// The error banner's action: finishes a failed history load first, then reconnects the socket.
    func retry() async {
        await loadPendingHistoryAndConnect()
    }

    private func loadPendingHistoryAndConnect() async {
        if let conversationId = pendingHistoryId {
            isLoadingHistory = true
            transcript.errorMessage = nil
            var detail: ConversationDetail?
            var failure: String?
            do {
                detail = try await client.getConversation(conversationId)
            } catch {
                failure = error.localizedDescription
            }
            // Another conversation was opened, or the store was reset, while this one loaded.
            guard pendingHistoryId == conversationId else { return }
            isLoadingHistory = false
            guard let detail else {
                transcript.errorMessage = failure
                return
            }
            transcript = ChatTranscript(detail: detail)
            pendingHistoryId = nil
        }
        connect()
    }

    func connect() {
        disconnect()
        transcript.errorMessage = nil

        guard let base = BaseURL.stored() else {
            transcript.errorMessage = "Set a valid Janus API URL in Settings."
            return
        }
        guard let token = TokenStore.load(kind: .session) else {
            transcript.errorMessage = "Sign in again to start chatting."
            return
        }
        guard let request = ChatEndpoint.request(
            baseURL: base, token: token, conversationId: transcript.conversationId
        ) else {
            transcript.errorMessage = "Set a valid Janus API URL in Settings."
            return
        }

        let socket = URLSession.shared.webSocketTask(with: request)
        task = socket
        socket.resume()
        receiveTask = Task { [weak self] in
            await self?.receiveLoop(socket)
        }
    }

    func disconnect() {
        receiveTask?.cancel()
        receiveTask = nil
        task?.cancel(with: .goingAway, reason: nil)
        task = nil
        transcript.connectionLost()
    }

    /// Clears all chat state, on sign-out or a server change.
    func reset() {
        disconnect()
        pendingHistoryId = nil
        isLoadingHistory = false
        transcript = ChatTranscript()
    }

    func send(_ text: String) async {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }
        guard let task else {
            transcript.errorMessage = "Not connected. Tap Reconnect and try again."
            return
        }
        transcript.appendUserMessage(trimmed)
        await sendFrame(ChatOutbound.message(trimmed), on: task)
    }

    func answer(_ request: ApprovalRequest, with decision: ApprovalDecision) async {
        guard let task else { return }
        transcript.answered(callId: request.callId)
        await sendFrame(ChatOutbound.approval(callId: request.callId, decision: decision), on: task)
    }

    /// Asks the server to stop the running reply; its `__END__` still follows.
    func stop() async {
        guard let task, transcript.isStreaming else { return }
        await sendFrame(ChatOutbound.stop(), on: task)
    }

    private func sendFrame(_ frame: String, on socket: URLSessionWebSocketTask) async {
        do {
            try await socket.send(.string(frame))
        } catch {
            transcript.errorMessage = "Failed to send: \(error.localizedDescription)"
        }
    }

    private func receiveLoop(_ socket: URLSessionWebSocketTask) async {
        do {
            while true {
                let message = try await socket.receive()
                // A loop whose socket was replaced must not write into the new conversation.
                guard !Task.isCancelled, socket === task else { return }
                if case let .string(text) = message {
                    transcript.apply(ChatFrame.parse(text))
                }
            }
        } catch {
            guard !Task.isCancelled, socket === task else { return }
            task = nil
            transcript.connectionLost()
            // The server's close reason (such as "Invalid Origin header") says more than the URL error.
            if let data = socket.closeReason, let reason = String(data: data, encoding: .utf8), !reason.isEmpty {
                transcript.errorMessage = "Chat disconnected: \(reason)"
            } else {
                transcript.errorMessage = "Chat disconnected: \(error.localizedDescription)"
            }
        }
    }
}
