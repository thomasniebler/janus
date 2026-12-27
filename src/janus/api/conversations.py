"""REST API router for conversation management."""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.services import chat_threads, live_chats
from janus.services.chat_threads import ChatThreadError, ChatThreadService
from janus.services.conversation_service import ConversationService

router = APIRouter(prefix="/api/conversations", tags=["conversations"])

#: Upper bound on the delegations list ``offset`` (JAN-208); far beyond any real conversation.
MAX_DELEGATIONS_OFFSET = 1_000_000
#: SQLite's largest integer: a bigger ``before`` answers 422 instead of overflowing (500).
MAX_MESSAGE_ID = 2**63 - 1


# ---------------------------------------------------------------------------
# Pydantic response schemas
# ---------------------------------------------------------------------------


class ToolCallResponse(BaseModel):
    """One tool call of an assistant message (JAN-249).

    ``args`` are redacted (a JSON value, or cut JSON text when too long);
    ``result_preview`` is untrusted plain text for display only.
    """

    model_config = ConfigDict(from_attributes=True)

    call_id: str
    tool_id: str | None
    tool_name: str
    phase: str
    args: Any = None
    args_truncated: bool
    result_preview: str | None
    result_truncated: bool
    duration_ms: int | None
    #: The user's chat approval decision (JAN-254) for a confirmation-required call, else ``None``.
    approval: str | None = None


class UIBlockResponse(BaseModel):
    """One UI block of an assistant message (JAN-252).

    ``payload`` is the validated block exactly as streamed in ``__UI_BLOCK__``
    (``id``, ``version``, ``type`` and the type's fields); it is model output,
    rendered as text by the client.
    """

    model_config = ConfigDict(from_attributes=True)

    block_id: str
    block_type: str
    schema_version: int
    payload: dict[str, Any]
    #: When the user answered or skipped a ``replies`` block, and the option they chose (``None`` = skipped).
    answered_at: datetime | None = None
    answer: str | None = None


class MessageResponse(BaseModel):
    """Response schema for a single conversation message."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    created_at: datetime
    tool_calls: list[ToolCallResponse] = []
    ui_blocks: list[UIBlockResponse] = []


class ConversationSummary(BaseModel):
    """Summary response for a conversation (no messages)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str | None
    created_at: datetime
    updated_at: datetime
    #: ``user``, or ``janus`` for a conversation an unattended run started (JAN-319).
    origin: str = "user"
    #: ``True`` until the owner opens it: a conversation Janus started (JAN-319), or a reply nobody watched.
    unread: bool = False
    #: ``running`` while Janus works on a reply, ``approval`` while a tool call waits for the user.
    activity: live_chats.Activity | None = None
    #: The user's one main chat, from which threads are started.
    is_main: bool = False
    #: The main chat a thread belongs to; ``None`` for the main chat and for a chat outside it.
    parent_id: int | None = None
    #: The task Janus wrote for a thread it started; ``None`` when the user started it.
    brief: str | None = None
    done_at: datetime | None = None
    #: What a thread (or the main chat) is doing; ``None`` for a chat outside the main chat.
    state: chat_threads.ThreadState | None = None
    #: The start of a thread's newest reply, as plain text.
    preview: str | None = None

    @classmethod
    def of(cls, db: Session, user_id: int, rows: list[models.Conversation]) -> "list[ConversationSummary]":
        """The user's conversations ``rows`` with what runs in each."""
        activities = live_chats.activities(user_id)
        statuses = ChatThreadService(db).statuses(user_id, [row for row in rows if row.is_main or row.parent_id])
        result = []
        for row in rows:
            update: dict[str, Any] = {"activity": activities.get(row.id)}
            if (thread := statuses.get(row.id)) is not None:
                update |= {"state": thread.state, "preview": thread.preview}
            result.append(ConversationSummary.model_validate(row).model_copy(update=update))
        return result


class MessagePage(BaseModel):
    """Some messages of a conversation, oldest first."""

    messages: list[MessageResponse]
    #: Whether older messages exist.
    has_earlier: bool = False


class ConversationDetail(ConversationSummary, MessagePage):
    """Detail response for a conversation including its messages (all, or the newest ``message_limit``)."""


class ThreadCreate(BaseModel):
    """Request schema for a thread the user starts."""

    #: The user's first message there, answered at once; without it the thread starts empty.
    text: str | None = Field(default=None, min_length=1, max_length=chat_threads.MAX_THREAD_MESSAGE_CHARS)


class ThreadUpdate(BaseModel):
    """Request schema for marking a thread as done, or opening it again."""

    done: bool


class DelegationResponse(BaseModel):
    """One delegated child task spawned from a conversation (JAN-208).

    ``objective``, ``result`` and ``error`` are model-produced or model-derived
    text, rendered as plain text by the client. The private claim token and the
    internal parent/child task ids are deliberately not exposed.
    """

    model_config = ConfigDict(from_attributes=True)

    delegation_id: str
    status: models.RuntimeDelegationStatus
    objective: str
    requested_tool_ids: list[str]
    allowed_tool_ids: list[str]
    result: str | None
    error: str | None
    depth: int
    created_at: datetime
    claimed_at: datetime | None
    completed_at: datetime | None


class DelegationPage(BaseModel):
    """One newest-first page of a conversation's delegated tasks plus pagination metadata."""

    items: list[DelegationResponse]
    total: int
    limit: int
    offset: int
    has_more: bool


class ConversationCreate(BaseModel):
    """Request schema for creating a new conversation."""

    title: str | None = None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/", response_model=list[ConversationSummary])
def list_conversations(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Returns all conversations belonging to the current user, newest first."""
    return ConversationSummary.of(db, user.id, ConversationService(db).list_conversations_for_user(user.id))


@router.post("/", response_model=ConversationSummary, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Creates a new empty conversation for the current user."""
    return ConversationService(db).create_conversation_for_user(user.id, title=payload.title)


@router.get("/main", response_model=ConversationSummary)
def get_main_chat(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Returns the user's main chat, created on first use."""
    return ConversationSummary.of(db, user.id, [ChatThreadService(db).main_chat(user.id)])[0]


@router.post("/main/threads", response_model=ConversationSummary, status_code=status.HTTP_201_CREATED)
def create_thread(
    payload: ThreadCreate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Starts a thread of the main chat; with ``text`` Janus answers it at once, also with no browser open."""
    try:
        thread = ChatThreadService(db).start_by_user(user.id, payload.text)
    except ChatThreadError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    return ConversationSummary.of(db, user.id, [thread])[0]


@router.patch("/{conversation_id}", response_model=ConversationSummary)
def update_thread(
    payload: ThreadUpdate,
    conversation: models.Conversation = Depends(security.get_owned_conversation),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Marks a thread as done, or opens it again."""
    try:
        ChatThreadService(db).set_done(conversation, payload.done)
    except ChatThreadError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    return ConversationSummary.of(db, user.id, [conversation])[0]


@router.post("/{conversation_id}/continue", status_code=status.HTTP_202_ACCEPTED)
def continue_conversation(
    conversation: models.Conversation = Depends(security.get_owned_conversation),
    db: Session = Depends(database.get_db),
    _user: models.User = Depends(security.get_current_user),
) -> dict[str, str]:
    """Answers the message (or the task) a restart or an error left without a reply."""
    try:
        ChatThreadService(db).resume(conversation)
    except ChatThreadError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    return {"status": "started"}


@router.get("/{conversation_id}/messages", response_model=MessagePage)
def list_messages(
    conversation: models.Conversation = Depends(security.get_owned_conversation),
    before: int | None = Query(default=None, ge=1, le=MAX_MESSAGE_ID),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(database.get_db),
    _user: models.User = Depends(security.get_current_user),
):
    """Returns the newest messages older than the message ``before``."""
    messages, has_earlier = ConversationService(db).messages_page(conversation, limit=limit, before=before)
    return MessagePage(
        messages=[MessageResponse.model_validate(message) for message in messages], has_earlier=has_earlier
    )


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation: models.Conversation = Depends(security.get_owned_conversation),
    message_limit: int | None = Query(default=None, ge=1, le=200),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Returns a conversation with its messages (the newest ``message_limit``, or all); opening it marks it read."""
    service = ConversationService(db)
    service.mark_read_for_user(conversation)
    if message_limit is None:
        messages, has_earlier = list(conversation.messages), False
    else:
        messages, has_earlier = service.messages_page(conversation, limit=message_limit)
    return ConversationDetail(
        **ConversationSummary.of(db, user.id, [conversation])[0].model_dump(),
        messages=[MessageResponse.model_validate(message) for message in messages],
        has_earlier=has_earlier,
    )


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation: models.Conversation = Depends(security.get_owned_conversation),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Deletes a conversation and all its messages."""
    # Its session works without a browser, so deleting the chat must end a reply still running.
    if conversation.is_main:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The main chat cannot be deleted.")
    live_chats.stop(user.id, conversation.id)
    if chat_threads.runner is not None:
        chat_threads.runner.forget(user.id, conversation.id)
    ConversationService(db).delete_conversation_for_user(conversation.id, user.id)


@router.get("/{conversation_id}/delegations", response_model=DelegationPage)
def list_conversation_delegations(
    conversation_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    # Bounded so an out-of-range value answers 422 instead of overflowing SQLite's integer (500).
    offset: int = Query(default=0, ge=0, le=MAX_DELEGATIONS_OFFSET),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Returns one newest-first page of the tasks Janus delegated from this conversation (JAN-208).

    Another user's conversation answers 404, the same as a missing one.
    """
    page = ConversationService(db).list_delegations_for_user(conversation_id, user.id, limit=limit, offset=offset)
    if page is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    rows, total = page
    return DelegationPage(
        items=[DelegationResponse.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
        has_more=offset + len(rows) < total,
    )
