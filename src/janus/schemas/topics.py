"""Schemas for tracked-topic API payloads."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from janus import models


class TopicRef(BaseModel):
    """The topic something belongs to, as its chip shows it."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str


class KnowledgeRef(BaseModel):
    """A concept, a person, a place or another entity, as its chip shows it."""

    id: int
    title: str
    #: ``models.KnowledgeEntityType``.
    type: str


class _PageState(BaseModel):
    """The wiki page of a topic or an entity, as a list shows it."""

    page_id: int | None = None
    #: The page has text.
    written: bool = False
    pending_proposals: int = 0


class OverviewTopic(_PageState):
    """One topic in the list."""

    id: int
    title: str
    status: models.TopicStatus
    pinned: bool
    is_group: bool
    parent_id: int | None = None
    #: The entries of the overview's ``knowledge`` linked to it.
    knowledge_ids: list[int]
    last_seen_at: datetime


class OverviewKnowledge(_PageState):
    """One knowledge entry in the list, and the topics it belongs to."""

    #: Null for a page whose subject is gone and that stayed because the user edited it.
    id: int | None = None
    title: str
    #: ``models.KnowledgeEntityType``, or ``page`` without a subject.
    type: str
    topic_ids: list[int]
    #: No source mentions it, so it stays away once deleted.
    can_delete: bool
    #: One of the overview's ``groups``.
    group_id: int | None = None
    #: Not worth a page: shown apart from the rest.
    put_away: bool = False
    updated_at: datetime


class KnowledgeGroupRef(BaseModel):
    """A group of knowledge entries."""

    id: int
    name: str


class GroupSuggestion(BaseModel):
    """Entries Janus would put into one group, or put away."""

    id: int
    kind: Literal["group", "put_away"]
    #: The group's name; null for ``put_away``.
    name: str | None = None
    entry_ids: list[int]


class TopicsOverview(BaseModel):
    """Every topic and every knowledge entry with a page, and how the entries are grouped."""

    topics: list[OverviewTopic]
    knowledge: list[OverviewKnowledge]
    groups: list[KnowledgeGroupRef]
    group_suggestions: list[GroupSuggestion]


class GroupDecision(BaseModel):
    """The answer to one suggestion; name and entries as the user left them."""

    id: int
    accept: bool
    name: str | None = None
    entry_ids: list[int] | None = None


class GroupDecisions(BaseModel):
    """Answers to suggestions, applied together."""

    decisions: list[GroupDecision] = Field(min_length=1, max_length=50)


class GroupName(BaseModel):
    """The name of a group."""

    name: str


class EntryPlace(BaseModel):
    """Where an entry stands: in a group (by name, created if new), in none, or put away."""

    group: str | None = None
    put_away: bool = False


class SortingAgain(BaseModel):
    """Whether Janus will look at the ungrouped entries again."""

    entries: int
    #: The automation that suggests groups is on.
    enabled: bool


class KnowledgeCreate(BaseModel):
    """A concept the user adds by hand."""

    name: str
    topic_id: int | None = None


class TopicSummary(BaseModel):
    """Compact tracked-topic payload used in lists and summaries."""

    id: int
    title: str
    summary: str | None = None
    marker_keywords: list[str] = []
    status: models.TopicStatus
    pinned: bool
    user_confirmed: bool
    origin: models.TopicOrigin
    #: The more abstract topic this one is filed under.
    parent_id: int | None = None
    parent: TopicRef | None = None
    #: A group topic gathers other topics and pages, and the mail its marker keywords match.
    is_group: bool = False
    confidence: models.ConfidenceLevel | None = None
    first_seen_at: datetime
    last_seen_at: datetime
    snoozed_until: datetime | None = None
    last_briefed_at: datetime | None = None
    last_digested_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    evidence_count: int = 0


class TopicEvidenceResponse(BaseModel):
    """One evidence row linked to a tracked topic."""

    id: int
    source_type: models.TopicEvidenceSource
    source_id: int | None = None
    excerpt: str | None = None
    evidence_role: models.TopicEvidenceRole
    created_at: datetime


class TopicDetail(TopicSummary):
    """Expanded tracked-topic payload with evidence rows."""

    evidence: list[TopicEvidenceResponse]


class TopicLink(BaseModel):
    """Puts a thread, a task, an automation or an artifact under a topic; ``topic_id`` null takes it out."""

    kind: Literal["thread", "task", "automation", "artifact"]
    item_id: int
    topic_id: int | None


class TopicThread(BaseModel):
    """A thread of a topic."""

    id: int
    title: str | None
    #: ``services.chat_threads.ThreadState``.
    state: Literal["empty", "waiting", "running", "approval", "interrupted", "open", "done"]
    #: The current step and how many there are, while Janus has a list of steps.
    step: int | None = None
    step_count: int | None = None
    preview: str | None = None
    updated_at: datetime


class TopicTask(BaseModel):
    """A task of the user about a topic."""

    id: int
    title: str
    done: bool
    due_at: datetime | None = None


class TopicAutomation(BaseModel):
    """An automation about a topic, with when it last ran."""

    id: int
    name: str
    enabled: bool
    kind: str
    last_run_at: datetime | None = None
    next_run_at: datetime | None = None


class TopicMention(BaseModel):
    """A mail or an event that is about a topic."""

    kind: Literal["email", "event"]
    id: int
    title: str
    at: datetime
    all_day: bool = False


class ArtifactSummary(BaseModel):
    """Something Janus made for the user, with its newest version."""

    id: int
    kind: Literal["text", "table", "chart", "image", "google_doc", "google_sheet"]
    title: str
    version: int
    #: What the newest version changed.
    note: str | None = None
    image_url: str | None = None
    #: The Google file.
    external_url: str | None = None
    topic: TopicRef | None = None
    updated_at: datetime


class Subtopic(BaseModel):
    """A topic filed directly under another one."""

    id: int
    title: str
    status: models.TopicStatus


class TopicContents(BaseModel):
    """Everything that belongs to one topic."""

    subtopics: list[Subtopic]
    threads: list[TopicThread]
    tasks: list[TopicTask]
    automations: list[TopicAutomation]
    artifacts: list[ArtifactSummary]
    #: The newest mentions; ``mention_count`` counts all of them.
    mentions: list[TopicMention]
    mention_count: int
    #: Entities its sources mention most, not linked yet.
    suggested_knowledge: list[KnowledgeRef]


class TopicNoteResponse(BaseModel):
    """Something that matters for one topic only."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str
    #: The user wrote or changed it; else Janus did.
    by_user: bool
    updated_at: datetime


class TopicNoteText(BaseModel):
    """What a note should say."""

    text: str


class BackfillTopic(BaseModel):
    """An existing topic that fits a group, and how many of its mails do."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    status: models.TopicStatus
    mail_count: int
    matching_mail_count: int


class BackfillPreview(BaseModel):
    """What older mail and which topics would go to a group."""

    mail_count: int
    topics: list[BackfillTopic]


class BackfillRequest(BaseModel):
    """The previewed topics to file under the group; its older mail is added in any case."""

    topic_ids: list[int]


class BackfillResult(BaseModel):
    """How much went to the group."""

    mail_count: int
    topic_count: int


class TopicCreate(BaseModel):
    """Payload for creating a manual tracked topic."""

    title: str
    summary: str
    marker_keywords: list[str]

    @field_validator("title", "summary")
    @classmethod
    def required_text_must_not_be_blank(cls, value: str) -> str:
        """Reject blank required text fields."""
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("field must not be blank")
        return cleaned

    @field_validator("marker_keywords")
    @classmethod
    def marker_keywords_must_not_be_empty(cls, value: list[str]) -> list[str]:
        """Require at least one non-blank marker keyword."""
        cleaned: list[str] = []
        seen: set[str] = set()
        for keyword in value:
            normalized = " ".join(keyword.split())
            if not normalized:
                continue
            dedupe_key = normalized.lower()
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            cleaned.append(normalized)
        if not cleaned:
            raise ValueError("marker_keywords must contain at least one non-blank keyword")
        return cleaned


class TopicUpdate(BaseModel):
    """Editable topic fields."""

    title: str | None = None
    summary: str | None = None
    marker_keywords: list[str] | None = None
    status: models.TopicStatus | None = None
    pinned: bool | None = None
    snoozed_until: datetime | None = None
    #: Files the topic under another topic; ``null`` moves it to the top level.
    parent_id: int | None = None

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, value: str | None) -> str | None:
        """Reject blank titles while allowing omitted values."""
        if value is not None and not value.strip():
            raise ValueError("title must not be blank")
        return value

    @field_validator("marker_keywords")
    @classmethod
    def normalize_marker_keywords(cls, value: list[str] | None) -> list[str] | None:
        """Trim, deduplicate, and preserve explicit empty lists for service-level handling."""
        if value is None:
            return None
        cleaned: list[str] = []
        seen: set[str] = set()
        for keyword in value:
            normalized = " ".join(keyword.split())
            if not normalized:
                continue
            dedupe_key = normalized.lower()
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            cleaned.append(normalized)
        return cleaned

    def includes(self, field_name: str) -> bool:
        """Return whether the client explicitly provided a field."""
        return field_name in self.model_fields_set
