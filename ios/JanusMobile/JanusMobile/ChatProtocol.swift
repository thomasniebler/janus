import Foundation

/// A paused `confirmation="required"` tool call waiting for the user's answer (`__TOOL_APPROVAL__`).
struct ApprovalRequest: Decodable, Identifiable, Equatable {
    let callId: String
    let toolName: String
    let displayName: String
    let riskLevel: String
    let reason: String
    let args: JSONValue?

    var id: String { callId }

    private enum CodingKeys: String, CodingKey {
        case callId = "call_id"
        case toolName = "tool_name"
        case displayName = "display_name"
        case riskLevel = "risk_level"
        case reason
        case args
    }
}

/// The user's answer to an approval request.
enum ApprovalDecision: String {
    case approve
    case deny
    /// Approve, and stop asking for this capability in chat.
    case always
}

/// One inbound `/ws/chat` frame, as a client that opened `?tool_events=1&page_ui=0` reads it.
enum ChatFrame: Equatable {
    case conversationId(Int)
    case start
    case end
    case stopped
    case error(String)
    case toolEvent(ToolCall)
    case approval(ApprovalRequest)
    /// Protocol metadata this client does not show.
    case ignored
    case text(String)

    private static let ignoredPrefixes = [
        "__TOOL_SELECTION__:", "__PLAN_EVENT__:", "__UI_ACTION__:", "__UI_INTROSPECT__:", "__UI_BLOCK__:",
        "__STEERED__:", "__TOOL_CALL__:", "__TOOL_RESULT__:", "__TOOL_HISTORY__:",
    ]

    static func parse(_ raw: String) -> ChatFrame {
        if raw == "__START__" { return .start }
        if raw == "__END__" { return .end }
        if raw == "__STOPPED__" { return .stopped }
        if let rest = stripping("__CONVERSATION_ID__:", from: raw) {
            return Int(rest).map(ChatFrame.conversationId) ?? .ignored
        }
        if let rest = stripping("__ERROR__:", from: raw) {
            return .error(rest)
        }
        if let rest = stripping("__TOOL_EVENT__:", from: raw) {
            return decode(ToolCall.self, from: rest).map(ChatFrame.toolEvent) ?? .ignored
        }
        if let rest = stripping("__TOOL_APPROVAL__:", from: raw) {
            return decode(ApprovalRequest.self, from: rest).map(ChatFrame.approval) ?? .ignored
        }
        if ignoredPrefixes.contains(where: raw.hasPrefix) {
            return .ignored
        }
        return .text(raw)
    }

    private static func stripping(_ prefix: String, from raw: String) -> String? {
        raw.hasPrefix(prefix) ? String(raw.dropFirst(prefix.count)) : nil
    }

    private static func decode<T: Decodable>(_ type: T.Type, from json: String) -> T? {
        try? JSONDecoder().decode(type, from: Data(json.utf8))
    }
}

/// The frames this client sends on `/ws/chat`.
enum ChatOutbound {
    static func message(_ text: String) -> String {
        encode(["type": "message", "text": text])
    }

    static func approval(callId: String, decision: ApprovalDecision) -> String {
        encode(["type": "tool_approval", "call_id": callId, "decision": decision.rawValue])
    }

    static func stop() -> String {
        encode(["type": "stop"])
    }

    private static func encode(_ payload: [String: String]) -> String {
        guard let data = try? JSONSerialization.data(withJSONObject: payload, options: [.sortedKeys]),
              let text = String(data: data, encoding: .utf8) else {
            return "{}"
        }
        return text
    }
}

struct ChatMessage: Identifiable, Equatable {
    enum Role: Equatable {
        case user
        case assistant
    }

    let id: UUID
    let role: Role
    var content: String
    var toolCalls: [ToolCall]

    init(role: Role, content: String, toolCalls: [ToolCall] = []) {
        id = UUID()
        self.role = role
        self.content = content
        self.toolCalls = toolCalls
    }
}

/// The state of one conversation on screen, changed only by the frames of its socket.
struct ChatTranscript: Equatable {
    private(set) var messages: [ChatMessage] = []
    private(set) var pendingApprovals: [ApprovalRequest] = []
    private(set) var isStreaming = false
    private(set) var conversationId: Int?
    /// Whether `conversationId` has survived a completed turn. The backend
    /// assigns the id before the first reply streams but only commits the row
    /// after `__END__`, so an error before that must discard the id: a
    /// reconnect with it is closed as a policy violation.
    private(set) var hasConfirmedTurn = false
    var errorMessage: String?

    /// Index of the reply being streamed, if any.
    private var openReply: Int?

    init() {}

    /// A stored conversation, as `GET /api/conversations/{id}` returns it.
    init(detail: ConversationDetail) {
        conversationId = detail.id
        hasConfirmedTurn = true
        messages = detail.messages.map { stored in
            ChatMessage(
                role: stored.role == "user" ? .user : .assistant,
                content: stored.content,
                toolCalls: stored.toolCalls
            )
        }
    }

    mutating func appendUserMessage(_ text: String) {
        messages.append(ChatMessage(role: .user, content: text))
    }

    /// The socket closed or was replaced: nothing is streaming and no call can be answered any more.
    mutating func connectionLost() {
        isStreaming = false
        openReply = nil
        pendingApprovals = []
    }

    /// The user answered `callId`; its card goes away while the call runs.
    mutating func answered(callId: String) {
        pendingApprovals.removeAll { $0.callId == callId }
    }

    mutating func apply(_ frame: ChatFrame) {
        switch frame {
        case let .conversationId(id):
            if id != conversationId {
                hasConfirmedTurn = false
            }
            conversationId = id
        case .start:
            isStreaming = true
            messages.append(ChatMessage(role: .assistant, content: ""))
            openReply = messages.count - 1
        case .end:
            isStreaming = false
            hasConfirmedTurn = true
            openReply = nil
            pendingApprovals = []
        case .stopped, .ignored:
            break
        case let .error(message):
            errorMessage = message.isEmpty ? "Chat encountered an error." : message
            isStreaming = false
            openReply = nil
            pendingApprovals = []
            if !hasConfirmedTurn {
                conversationId = nil
            }
        case let .toolEvent(event):
            let index = replyIndex()
            if let existing = messages[index].toolCalls.firstIndex(where: { $0.callId == event.callId }) {
                messages[index].toolCalls[existing] = event
            } else {
                messages[index].toolCalls.append(event)
            }
            if event.phase != "start" {
                pendingApprovals.removeAll { $0.callId == event.callId }
            }
        case let .approval(request):
            if !pendingApprovals.contains(where: { $0.callId == request.callId }) {
                pendingApprovals.append(request)
            }
        case let .text(token):
            messages[replyIndex()].content += token
        }
    }

    /// The reply being streamed; one is opened when a frame arrives outside `__START__`/`__END__`.
    private mutating func replyIndex() -> Int {
        if let openReply {
            return openReply
        }
        messages.append(ChatMessage(role: .assistant, content: ""))
        let index = messages.count - 1
        openReply = index
        return index
    }
}
