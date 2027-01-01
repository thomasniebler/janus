import Foundation

struct User: Decodable {
    let id: Int
    let username: String
    let isAdmin: Bool

    private enum CodingKeys: String, CodingKey {
        case id
        case username
        case isAdmin = "is_admin"
    }
}

struct Email: Decodable, Identifiable {
    let id: Int
    let sender: String
    let subject: String
    let snippet: String
    let priority: String
    let receivedAt: String

    private enum CodingKeys: String, CodingKey {
        case id
        case sender
        case subject
        case snippet
        case priority
        case receivedAt = "received_at"
    }
}

struct PlannerEvent: Decodable, Identifiable {
    let id: Int
    let title: String
    let startTime: String
    let endTime: String
    let location: String?

    private enum CodingKeys: String, CodingKey {
        case id
        case title
        case startTime = "start_time"
        case endTime = "end_time"
        case location
    }
}

struct PlannerTask: Decodable, Identifiable {
    let id: Int
    let title: String
    let status: String
    let urgency: String

    private enum CodingKeys: String, CodingKey {
        case id
        case title
        case status
        case urgency
    }
}

struct DashboardData: Decodable {
    let importantEmails: [Email]
    let allEmails: [Email]
    let events: [PlannerEvent]
    let tasks: [PlannerTask]
    let now: String

    private enum CodingKeys: String, CodingKey {
        case importantEmails = "important_emails"
        case allEmails = "all_emails"
        case events
        case tasks
        case now
    }
}

struct LoginRequest: Encodable {
    let username: String
    let password: String
}

struct LoginResponse: Decodable {
    let accessToken: String

    private enum CodingKeys: String, CodingKey {
        case accessToken = "access_token"
    }
}

// MARK: - Inbox

/// One thing waiting for the owner (`GET /api/inbox`). `title` and `summary` are untrusted plain text.
struct InboxItem: Decodable, Identifiable, Equatable {
    let kind: String
    let itemId: Int
    let title: String
    let summary: String
    let createdAt: String
    let risk: String
    let actions: [String]

    /// Unique across kinds, which share one id space each.
    var id: String { "\(kind):\(itemId)" }

    var kindLabel: String {
        switch kind {
        case "chat_approval": return "Janus needs your approval"
        case "conversation": return "Janus wrote to you"
        case "planner_suggestion": return "Planner suggestion"
        case "trigger_proposal": return "Automation proposal"
        case "peer_question": return "Question from a peer"
        case "vacation_proposal": return "Turn on vacation mode?"
        case "coach_question": return "Your coach"
        default: return "Janus"
        }
    }

    private enum CodingKeys: String, CodingKey {
        case kind
        case itemId = "id"
        case title
        case summary
        case createdAt = "created_at"
        case risk
        case actions
    }
}

struct InboxResponse: Decodable {
    let items: [InboxItem]
}

struct DeviceTokenRequest: Encodable {
    let name: String
}

struct DeviceTokenCreated: Decodable {
    let id: Int
    let token: String
}

// MARK: - Conversations

struct ConversationSummary: Decodable, Identifiable, Hashable {
    let id: Int
    let title: String?
    let updatedAt: String
    let origin: String
    let unread: Bool

    private enum CodingKeys: String, CodingKey {
        case id
        case title
        case updatedAt = "updated_at"
        case origin
        case unread
    }
}

/// One tool call, as stored with a message and as streamed in a `__TOOL_EVENT__` frame.
struct ToolCall: Decodable, Identifiable, Equatable {
    let callId: String
    let toolName: String
    /// `start`, then `end`, `error` or `blocked`.
    var phase: String
    var args: JSONValue?
    var resultPreview: String?
    /// The approval decision for a confirmation-required call, else `nil`.
    var approval: String?

    var id: String { callId }

    private enum CodingKeys: String, CodingKey {
        case callId = "call_id"
        case toolName = "tool_name"
        case phase
        case args
        case resultPreview = "result_preview"
        case approval
    }
}

struct ConversationMessage: Decodable {
    let id: Int
    let role: String
    let content: String
    let toolCalls: [ToolCall]

    private enum CodingKeys: String, CodingKey {
        case id
        case role
        case content
        case toolCalls = "tool_calls"
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        id = try container.decode(Int.self, forKey: .id)
        role = try container.decode(String.self, forKey: .role)
        content = try container.decode(String.self, forKey: .content)
        toolCalls = try container.decodeIfPresent([ToolCall].self, forKey: .toolCalls) ?? []
    }
}

struct ConversationDetail: Decodable {
    let id: Int
    let title: String?
    let messages: [ConversationMessage]
}

// MARK: - Background tasks

struct RuntimeTask: Decodable, Identifiable, Hashable {
    let source: String
    let refId: String
    let title: String
    let status: String
    let createdAt: String
    let stepCount: Int
    let completedStepCount: Int
    let currentStep: String?

    var id: String { "\(source):\(refId)" }

    /// The detail endpoint's path segment for this task.
    var detailPath: String {
        source == "delegated" ? "delegations/\(refId)" : "triggers/\(refId)"
    }

    private enum CodingKeys: String, CodingKey {
        case source
        case refId = "ref_id"
        case title
        case status
        case createdAt = "created_at"
        case stepCount = "step_count"
        case completedStepCount = "completed_step_count"
        case currentStep = "current_step"
    }
}

struct RuntimeTaskPage: Decodable {
    let items: [RuntimeTask]
}

struct RuntimeTaskStep: Decodable, Identifiable {
    let stepId: String
    let objective: String
    let status: String
    let output: String?
    let error: String?

    var id: String { stepId }

    private enum CodingKeys: String, CodingKey {
        case stepId = "step_id"
        case objective
        case status
        case output
        case error
    }
}

struct RuntimeTaskDetail: Decodable {
    let objective: String?
    let status: String
    let steps: [RuntimeTaskStep]
    let lastError: String?
    let delegationResult: String?
    let delegationError: String?

    private enum CodingKeys: String, CodingKey {
        case objective
        case status
        case steps
        case lastError = "last_error"
        case delegationResult = "delegation_result"
        case delegationError = "delegation_error"
    }
}

// MARK: - Skills

struct Skill: Decodable, Identifiable, Hashable {
    let id: Int
    let name: String
    let description: String
}

struct SkillDetail: Decodable {
    let id: Int
    let name: String
    let description: String
    let content: String
}

/// A repeated tool routine the user could turn into a skill (`GET /api/skills/suggestions`).
struct SkillSuggestion: Decodable, Identifiable {
    let key: String
    let tools: [String]
    let chats: Int
    let intent: String?

    var id: String { key }
}

struct SkillSuggestionDismiss: Encodable {
    let key: String
}
