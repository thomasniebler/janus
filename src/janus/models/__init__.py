"""SQLAlchemy models for Janus database, grouped by domain (JAN-136).

Every model, enum and helper is re-exported here, so ``from janus import models`` /
``models.X`` and ``from janus.models import X`` keep working. The declarative base is
``janus.database.Base``; ``models.database`` stays available for ``alembic/env.py`` and
``models.utcnow`` for the e2e seed scripts.
"""

from janus import database
from janus.models.a2a import (
    A2AAgent,
    A2AConnectionQuestion,
    A2APeer,
    A2APeerQuestion,
    A2APeerToken,
    A2APendingAnswer,
)
from janus.models.agents import (
    AgentSkill,
    CharacterProfile,
)
from janus.models.approvals import ChatApproval
from janus.models.artifacts import Artifact, ArtifactVersion
from janus.models.attachments import ChatAttachment
from janus.models.auth import (
    DeviceToken,
    HeldMessage,
    LoginCode,
    OAuthConnection,
    OAuthState,
    PushPreferences,
    PushSubscription,
    RevokedSession,
)
from janus.models.coaches import (
    Coach,
    CoachChange,
    CoachCheckin,
    CoachReview,
)
from janus.models.conversations import (
    ChatEpisode,
    ChatHandover,
    Conversation,
    ConversationMessage,
    ConversationOrigin,
    ConversationToolCall,
    ConversationUIBlock,
    JanusNote,
    MessageRole,
    ThreadReply,
)
from janus.models.delegation import (
    PlanRuntimeState,
    RuntimeDelegation,
    RuntimeDelegationStatus,
)
from janus.models.email import (
    EmailAccount,
    EmailClarificationRequest,
    EmailRecord,
    Rule,
    SentMail,
)
from janus.models.enums import (
    CONNECTED_PLANNER_PROVIDERS,
    AgentMemoryCategory,
    AgentMemoryCompactionStatus,
    AgentMemoryPin,
    AgentMemorySource,
    AgentMemoryStatus,
    AgentMemoryVerification,
    BriefingEmailWindow,
    CalendarEventSource,
    ClarificationStatus,
    ConfidenceLevel,
    ConnectedPlannerProvider,
    DashboardWidgetKey,
    LLMProvider,
    MCPDiscoveryStatus,
    MCPTransport,
    MonitorStatus,
    PlannerItemKind,
    PlannerItemSource,
    PlannerLinkSource,
    PlannerSuggestionStatus,
    PlannerSuggestionType,
    Priority,
    Provider,
    ReminderKind,
    ReminderStatus,
    TaskBackend,
    TaskStatus,
    TaskUrgency,
    TopicEvidenceRole,
    TopicEvidenceSource,
    TopicExtractionScope,
    TopicOrigin,
    TopicStatus,
    TopicSuggestionStatus,
    TopicSuggestionType,
    WhatsAppConnectionStatus,
    WhatsAppConversationType,
    WhatsAppMessageDirection,
    WhatsAppPairingState,
    WhatsAppSetupStatus,
)
from janus.models.events import (
    ErrorGroup,
    Event,
    EventType,
)
from janus.models.llm_usage import LlmUsageDay
from janus.models.mcp import (
    MCPCredential,
    MCPDiscoveredTool,
    MCPServer,
)
from janus.models.memory import (
    AgentMemoryCompactionRun,
    AgentMemoryFact,
)
from janus.models.planner import (
    CalendarEvent,
    PlannerAccount,
    PlannerEvent,
    PlannerLink,
    PlannerSuggestion,
    PlannerTask,
    TaskRecord,
)
from janus.models.reminders import (
    ReminderMemory,
)
from janus.models.run_transcript import RunTranscriptEntry
from janus.models.settings import (
    Settings,
)
from janus.models.skill_suggestions import SkillSuggestion, SkillSuggestionStatus
from janus.models.telegram import TelegramBot
from janus.models.topics import (
    TopicEvidence,
    TopicNote,
    TopicSuggestion,
    TopicTrackingPreference,
    TrackedTopic,
)
from janus.models.triggers import (
    AutomationBudget,
    RuntimeTrigger,
    RuntimeTriggerKind,
    RuntimeTriggerStatus,
    ToolCategoryPolicy,
    ToolPolicy,
    ToolPolicyMode,
    TriggerDefinition,
    TriggerDefinitionKind,
    TriggerDefinitionOrigin,
    TriggerProposalStatus,
)
from janus.models.undo import ToolUndo
from janus.models.users import (
    DashboardWidgetPreference,
    NotificationPreference,
    User,
)
from janus.models.vacation import VacationItem, VacationPeriod
from janus.models.watch import WatchConnection, WatchNight, WatchRun
from janus.models.webhooks import WebhookEndpoint
from janus.models.whatsapp import (
    WhatsAppAccount,
    WhatsAppConversation,
    WhatsAppMessage,
    WhatsAppSetupSession,
)
from janus.time_utils import utcnow


def to_dict(obj):
    """Helper to convert SQLAlchemy models to dictionaries."""
    if obj is None:
        return None
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}


# Models split into their own modules are re-exported: callers keep using ``models.X``.
from janus.models_character import (  # noqa: E402  (JAN-301)
    CharacterStateChange,
    CharacterStateProposal,
    CharacterStateRecord,
)
from janus.models_history import HistoryDecision, HistoryScan, HistoryTimelineSetting  # noqa: E402
from janus.models_images import GeneratedImage  # noqa: E402  (JAN-253)
from janus.models_knowledge import (  # noqa: E402
    KnowledgeChunk,
    KnowledgeEmbedding,
    KnowledgeEntity,
    KnowledgeEntityType,
    KnowledgeGroup,
    KnowledgeGroupSuggestion,
    KnowledgeLlmUsage,
    KnowledgeMention,
    KnowledgeMergeSuggestion,
    KnowledgeMergeSuggestionStatus,
    KnowledgePreference,
    KnowledgeRelation,
    KnowledgeRelationEvidence,
    KnowledgeSource,
    KnowledgeSourceStatus,
    KnowledgeSourceType,
    TopicKnowledge,
    WikiPage,
    WikiPageRevision,
)
from janus.models_safety import InjectionClassification, InjectionClassifierSettings  # noqa: E402  (JAN-289)
from janus.models_self_evolution import SelfEvolutionAction, SelfEvolutionSettings  # noqa: E402  (JAN-320)
from janus.models_toolsets import RuntimeToolSelection  # noqa: E402  (JAN-300)

__all__ = [
    "AutomationBudget",
    "RunTranscriptEntry",
    "Artifact",
    "ArtifactVersion",
    "AgentMemoryCompactionRun",
    "AgentMemoryCompactionStatus",
    "AgentMemoryFact",
    "AgentMemorySource",
    "AgentMemoryCategory",
    "AgentMemoryPin",
    "AgentMemoryStatus",
    "AgentMemoryVerification",
    "AgentSkill",
    "BriefingEmailWindow",
    "CalendarEvent",
    "CalendarEventSource",
    "CharacterProfile",
    "CharacterStateChange",
    "CharacterStateProposal",
    "CharacterStateRecord",
    "ClarificationStatus",
    "ConfidenceLevel",
    "ConnectedPlannerProvider",
    "Coach",
    "CoachChange",
    "CoachCheckin",
    "CoachReview",
    "Conversation",
    "ConversationMessage",
    "ConversationOrigin",
    "ConversationToolCall",
    "ConversationUIBlock",
    "ChatApproval",
    "ToolUndo",
    "ChatAttachment",
    "ChatEpisode",
    "HistoryDecision",
    "HistoryScan",
    "HistoryTimelineSetting",
    "ChatHandover",
    "JanusNote",
    "DashboardWidgetKey",
    "DashboardWidgetPreference",
    "DeviceToken",
    "LoginCode",
    "HeldMessage",
    "PushPreferences",
    "PushSubscription",
    "EmailAccount",
    "EmailClarificationRequest",
    "EmailRecord",
    "ErrorGroup",
    "Event",
    "EventType",
    "GeneratedImage",
    "InjectionClassification",
    "InjectionClassifierSettings",
    "KnowledgeChunk",
    "KnowledgeEmbedding",
    "KnowledgeEntity",
    "KnowledgeGroup",
    "KnowledgeGroupSuggestion",
    "KnowledgeEntityType",
    "KnowledgeLlmUsage",
    "KnowledgeMention",
    "KnowledgeMergeSuggestion",
    "KnowledgeMergeSuggestionStatus",
    "KnowledgePreference",
    "KnowledgeRelation",
    "KnowledgeRelationEvidence",
    "KnowledgeSource",
    "KnowledgeSourceStatus",
    "KnowledgeSourceType",
    "LLMProvider",
    "A2AAgent",
    "A2AConnectionQuestion",
    "A2APeer",
    "A2APeerToken",
    "A2APeerQuestion",
    "A2APendingAnswer",
    "MCPCredential",
    "MCPDiscoveredTool",
    "MCPDiscoveryStatus",
    "MCPServer",
    "MCPTransport",
    "MessageRole",
    "MonitorStatus",
    "NotificationPreference",
    "OAuthConnection",
    "OAuthState",
    "PlanRuntimeState",
    "PlannerAccount",
    "PlannerEvent",
    "PlannerItemKind",
    "PlannerItemSource",
    "PlannerLink",
    "PlannerLinkSource",
    "PlannerSuggestion",
    "PlannerSuggestionStatus",
    "PlannerSuggestionType",
    "PlannerTask",
    "Priority",
    "CONNECTED_PLANNER_PROVIDERS",
    "Provider",
    "ReminderKind",
    "ReminderMemory",
    "ReminderStatus",
    "RevokedSession",
    "Rule",
    "SentMail",
    "RuntimeDelegation",
    "RuntimeDelegationStatus",
    "RuntimeToolSelection",
    "RuntimeTrigger",
    "RuntimeTriggerKind",
    "RuntimeTriggerStatus",
    "SelfEvolutionAction",
    "SelfEvolutionSettings",
    "Settings",
    "TaskRecord",
    "ThreadReply",
    "TaskBackend",
    "TaskStatus",
    "TaskUrgency",
    "ToolPolicy",
    "ToolCategoryPolicy",
    "ToolPolicyMode",
    "TopicEvidence",
    "TopicKnowledge",
    "TopicEvidenceRole",
    "TopicEvidenceSource",
    "TopicExtractionScope",
    "TopicNote",
    "TopicOrigin",
    "TopicStatus",
    "TopicSuggestion",
    "TopicSuggestionStatus",
    "TopicSuggestionType",
    "TopicTrackingPreference",
    "TrackedTopic",
    "TriggerDefinition",
    "TriggerDefinitionKind",
    "TriggerDefinitionOrigin",
    "TriggerProposalStatus",
    "User",
    "WhatsAppAccount",
    "WhatsAppConnectionStatus",
    "WhatsAppConversation",
    "WhatsAppConversationType",
    "WhatsAppMessage",
    "WhatsAppMessageDirection",
    "WhatsAppPairingState",
    "WhatsAppSetupSession",
    "WhatsAppSetupStatus",
    "WikiPage",
    "WikiPageRevision",
    "database",
    "to_dict",
    "utcnow",
    "VacationItem",
    "VacationPeriod",
    "WatchConnection",
    "WatchNight",
    "WatchRun",
    "WebhookEndpoint",
    "LlmUsageDay",
    "SkillSuggestion",
    "SkillSuggestionStatus",
    "TelegramBot",
]
