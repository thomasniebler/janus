"""Schemas of the "Waiting for you" list and the answer to an approval request."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel

from janus.schemas.inbox import _as_utc
from janus.schemas.topics import TopicRef

UtcDatetime = Annotated[datetime, AfterValidator(_as_utc)]

WaitingKind = Literal[
    "approval",
    "question",
    "mail",
    "planner_suggestion",
    "coach_question",
    "peer_question",
    "conversation",
    "trigger_proposal",
    "vacation_proposal",
    "memory_check",
    "memory_question",
]


class ThreadRef(BaseModel):
    """The conversation something was asked in."""

    id: int
    title: str
    #: Whether it is the main chat; a thread otherwise.
    is_main: bool = False


class ApprovalDetail(BaseModel):
    """The tool call that waits, as its card in the chat shows it."""

    call_id: str
    tool_id: str
    tool_name: str
    display_name: str
    risk_level: str
    reason: str
    #: Complete, with credentials redacted; model-written text.
    args: Any


class QuestionDetail(BaseModel):
    """A question of a thread, answered with ``POST /api/conversations/{thread}/ui-blocks/{block_id}/answer``."""

    block_id: str
    options: list[str]


class SuggestionDetail(BaseModel):
    """What a planner suggestion would add or change."""

    suggestion_type: Literal["task", "event", "task_update", "event_update"]
    when: UtcDatetime | None = None
    all_day: bool = False
    sender: str | None = None


class WaitingItem(BaseModel):
    """One thing that waits for the user. ``title`` and ``detail`` are untrusted plain text."""

    kind: WaitingKind
    id: int
    #: Work stands still until the user answers.
    is_blocking: bool = False
    title: str
    detail: str = ""
    created_at: UtcDatetime
    #: Where in the app the user sees it whole.
    open_url: str
    thread: ThreadRef | None = None
    topic: TopicRef | None = None
    approval: ApprovalDetail | None = None
    question: QuestionDetail | None = None
    suggestion: SuggestionDetail | None = None


class TidyingCount(BaseModel):
    """Housekeeping of one kind that nobody is in a hurry for."""

    kind: Literal["knowledge", "wiki", "skills", "character"]
    count: int


class WaitingList(BaseModel):
    """Everything that waits for the user: what blocks work first, each part newest first."""

    items: list[WaitingItem]
    #: Not part of the number the owl shows.
    tidying: list[TidyingCount]


class ApprovalAnswer(BaseModel):
    """The user's answer to an approval request."""

    #: ``always`` approves this call and stops asking for the tool in chat.
    decision: Literal["approve", "deny", "always"]
