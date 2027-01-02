"""Interactive agent chat WebSocket endpoint.

Runs entirely through the plan-driven runtime adapter (JAN-163): each
inbound message is turned into a plan step with a freshly authorized,
per-message toolset instead of a required ``agent_id`` selection and a
toolset cached for the lifetime of the conversation. Tool availability is
gated by real per-user connection state (mail/calendar/jira/dashboard, via
``capability_profile.user_connected_capabilities`` -- JAN-171); memory,
topics, and local-planner tools are always available (JAN-201), and
skill-library tools are admin-only. The system prompt is rendered from the
user's character constitution (``GET/PUT /api/character``) plus the flat
skill library.

``confirmation="required"`` tools are not pre-confirmed: each call pauses
for the user's approval (JAN-254, ``services/tool_approval.py``); one the
user switched *Off in chat* is not requested at all (JAN-306). The
socket is read by a background task (``websocket/chat_inbox.py``) so the
answer can arrive while the reply is still streaming. Page actions (JAN-251,
``services/ui_actions.py``) and UI introspection (JAN-284,
``services/ui_introspection.py``) use the same reader for the client's results.
UI blocks (JAN-252, ``services/ui_blocks.py``) are streamed after their
``render_ui`` (or ``generate_image``, JAN-253) call and stored with the reply.

Before each message the utility model narrows the authorized toolset to what
the message needs (JAN-300, ``janus.toolset_selection``); the conversation
keeps earlier selections, and ``request_tools`` adds a left-out toolbox to
the running reply and the ones after it. The choice and its reason travel in ``__TOOL_SELECTION__``.

The user can stop a running reply (``{"type": "stop"}``) or add a message to
it (``{"type": "steer"}``); ``websocket/chat_turn_control.py`` owns both. A
stopped reply ends with ``__STOPPED__`` and is stored with a closing note; a
steer the turn read is stored as a user message before the reply. A message
can carry files uploaded before (``attachments``, ``services/chat_attachments.py``). One
sent with ``"input_mode": "voice"`` asks for a short, speakable reply.
"""

import asyncio
import contextlib
import json
import logging
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from functools import partial

from fastapi import Depends, WebSocket, WebSocketDisconnect, status
from sqlalchemy import update
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import ObjectDeletedError, StaleDataError

from janus import (
    agent_runtime,
    config,
    database,
    event_logger,
    llm_service,
    llm_usage,
    models,
    prompt_injection,
    security,
    tool_policy,
    toolset_selection,
)
from janus.agent_toolboxes.remote_mcp import chat_allowed_tool_ids
from janus.agent_toolboxes.shared import TurnToolCall
from janus.agent_toolboxes.threads import FINISH_THREAD_TOOL_NAME, bigger_than_quick
from janus.agent_tools import build_managed_registry
from janus.capability_profile import user_connected_capabilities
from janus.offered_tools import OfferedTools
from janus.runtime_adapter import INJECTION_REFUSAL_REASON, TASK_MODE_ALLOWED_TOOL_IDS, PreparedStep, RuntimeAdapter
from janus.schemas.conversations import AttachmentResponse
from janus.services import (
    character_state_service,
    chat_approvals,
    chat_attachments,
    chat_condense,
    chat_episodes,
    chat_history,
    chat_questions,
    chat_replies,
    chat_threads,
    image_store,
    live_chats,
    mail_cards,
    memory_curation,
    page_context,
    plan_step_events,
    thread_handovers,
    thread_notes,
    thread_todos,
    tool_call_events,
    tool_undo,
    toolset_store,
    ui_blocks,
    work_steps,
)
from janus.services.agent_events import StepLimit
from janus.services.conversation_service import ConversationService
from janus.services.llm_messages import REPLAY_MAX_TURNS, HistoryTurn, MessageAttachment
from janus.services.tool_approval import ToolApprovalBroker
from janus.services.ui_actions import UIActionBroker
from janus.services.ui_introspection import UIIntrospectionBroker
from janus.time_utils import utcnow
from janus.toolset_selection import ToolsetChoice
from janus.websocket import chat_frames, chat_turn_control
from janus.websocket.chat_inbox import ChatClient, ChatInbox
from janus.websocket.chat_transport import WebSocketTransport
from janus.websocket.chat_turn_control import TurnControl

logger = logging.getLogger("janus")

CONVERSATION_DELETED_MESSAGE = "This conversation was deleted."


class ConversationDeletedError(Exception):
    """The connection's conversation was deleted (for example from another tab) while a turn was running."""


def _conversation_exists(db: Session, conversation_id: int, user_id: int) -> bool:
    """Whether the user's conversation row is still there (owner-scoped)."""
    row = (
        db.query(models.Conversation.id)
        .filter(models.Conversation.id == conversation_id, models.Conversation.user_id == user_id)
        .first()
    )
    return row is not None


def _require_conversation(db: Session, conversation_id: int, user_id: int) -> None:
    """Raise :class:`ConversationDeletedError` unless the user's conversation row is still there."""
    if not _conversation_exists(db, conversation_id, user_id):
        raise ConversationDeletedError(conversation_id)


def _commit_turn(db: Session, conversation_id: int, user_id: int) -> None:
    """Commit the turn's writes; raise :class:`ConversationDeletedError` if the conversation is gone.

    A conversation deleted while a turn is in flight makes the turn's
    ``UPDATE conversations`` match no row: its writes are rolled back (no
    orphaned messages). A commit with no ``UPDATE conversations`` (the
    post-reply tail of a later message, when there is no title to store)
    raises nothing, so the row is checked after every commit as well. Either
    way the turn ends with a plain notice instead of a generic chat error.
    Any other stale-row conflict is re-raised unchanged.
    """
    try:
        db.commit()
    except (StaleDataError, ObjectDeletedError):
        db.rollback()
        if not _conversation_exists(db, conversation_id, user_id):
            raise ConversationDeletedError(conversation_id) from None
        raise
    _require_conversation(db, conversation_id, user_id)


def _remember_always_allow(user_id: int, entry) -> None:
    """Switch ``entry`` to *Always allow* in chat after the approval card's button (JAN-359).

    Runs on the tool's worker thread, so it uses its own short-lived session.
    """
    db = database.SessionLocal()
    try:
        tool_policy.update_policy(db, user_id, entry.id, chat_mode=tool_policy.CHAT_MODE_ALWAYS, entry=entry)
    finally:
        db.close()


async def _end_on_error(db: Session, inbox: ChatInbox, error: Exception) -> None:
    """End the session after a failed turn: a deleted conversation is a notice, anything else a chat error."""
    if isinstance(error, ConversationDeletedError):
        logger.info("WebSocket chat: conversation %s was deleted during a turn", error)
        await inbox.fail(CONVERSATION_DELETED_MESSAGE, keep=False)
        return
    logger.error(f"WebSocket chat error: {error}")
    unseen = inbox.key is not None and not inbox.watched
    await inbox.fail(llm_service.user_facing_llm_error(error))
    if unseen:
        # Marked new in the list, so the user finds out that no reply is coming.
        db.rollback()
        db.execute(update(models.Conversation).where(models.Conversation.id == inbox.key[1]).values(unread=True))
        db.commit()


async def _join_live_session(client: ChatClient, user_id: int, conversation_id: int | None) -> bool:
    """Watch the conversation's live session, if it has one, until the client leaves; return whether it did."""
    session = live_chats.get(user_id, conversation_id) if conversation_id is not None else None
    if not isinstance(session, ChatInbox) or session.ended:
        return False
    with contextlib.suppress(WebSocketDisconnect, RuntimeError):
        await client.transport.send_text(chat_frames.conversation(conversation_id).frame)
        return await session.attach(client)
    return True


def _build_janus_system_prompt(
    db: Session, user: models.User, conversation: models.Conversation, *, can_start_threads: bool
) -> str:
    """Return the chat system prompt: the character constitution, the skill library, and what kind of chat this is."""
    constitution, state = character_state_service.prompt_character(db, user.id)
    return agent_runtime.build_janus_system_prompt(
        constitution,
        agent_runtime.load_skill_library(db),
        character_state=state,
        progress_updates=True,
        memory_index=memory_curation.index_facts(db, user.id),
        situation=thread_notes.system_note(conversation, can_start=can_start_threads),
    )


def _safety_notice(prepared: PreparedStep) -> str:
    """Return the turn's prompt-injection notice (JAN-127), or ``""`` when nothing was flagged."""
    return prompt_injection.chat_safety_notice(
        ((call.tool_name, call.injection_rules) for call in prepared.trace.detections()),
        (record.tool_name for record in prepared.call_log.refused() if record.detail == INJECTION_REFUSAL_REASON),
    )


def _with_page_context(prepared: PreparedStep, user_msg: str, snapshot: dict[str, object] | None) -> str:
    """Return the model's copy of the message with the page snapshot as an untrusted block (JAN-250).

    A snapshot with item labels (other people's text) is recorded in the
    turn trace like an untrusted read, so a flagged label escalates
    consequential tools and appears in the safety notice (JAN-127).
    """
    if not snapshot:
        return user_msg
    scan = page_context.scan_page_context(snapshot)
    if page_context.carries_labels(snapshot):
        tool_id = page_context.PAGE_CONTEXT_TOOL_ID
        prepared.trace.record(TurnToolCall(tool_id, tool_id, True, scan.rules))
    if scan.suspected:
        # Rule ids only, never the untrusted text (see injection_guard.log_detection).
        event_logger.log(
            models.EventType.WARNING,
            "PromptInjectionGuard",
            "Suspected prompt injection in page_context",
            {"task_id": prepared.task.task_id, "step_id": prepared.step.step_id, "rules": list(scan.rules)},
        )
    return page_context.with_page_context(user_msg, snapshot, scan=scan)


#: The toolboxes that see and use the open page of the web app.
PAGE_TOOL_IDS = ("ui_actions", "ui_introspection")

#: Added to the selector's view of a message sent while a Janus page is open (no page content).
_PAGE_OPEN_NOTE = "(The user sent this from an open page of the Janus web UI.)"


async def _select_chat_toolset(
    db: Session,
    user: models.User,
    adapter: RuntimeAdapter,
    *,
    task_id: str,
    step_id: str,
    objective: str,
    requested_tool_ids: tuple[str, ...],
    allowed_tool_ids: frozenset[str],
    granted_capabilities: frozenset[str],
    utility_llm: llm_service.LLMService | None,
) -> ToolsetChoice | None:
    """Return this message's brain-selected toolset (JAN-300), or ``None`` when selection is off.

    The utility model picks from the message's authorized entries, off the
    event loop and bounded by ``tool_selection_timeout_seconds``; what earlier
    messages selected and what ``request_tools`` added stay in. Any failure
    falls back to every authorized tool.
    """
    if not config.settings.tool_selection_enabled:
        return None
    candidates = toolset_selection.authorized_candidates(
        adapter,
        task_id=task_id,
        step_id=step_id,
        task_mode="chat",
        requested_tool_ids=requested_tool_ids,
        allowed_tool_ids=allowed_tool_ids,
        granted_capabilities=granted_capabilities,
    )
    previous = toolset_store.latest_for_task(db, user.id, task_id)
    selector = None
    if config.settings.tool_selection_mode == "on_demand":
        # No model call before the reply. With a page of the web app open, the tools that see and use it come along.
        selector = toolset_selection.core_selector(*(PAGE_TOOL_IDS if _PAGE_OPEN_NOTE in objective else ()))
    elif utility_llm is not None and toolset_selection.needs_selector(candidates):
        try:
            # Its own client with a hard request timeout, so a hung provider frees its slot (JAN-300).
            bounded = toolset_selection.utility_service(db, config.settings.tool_selection_timeout_seconds)
            selector = toolset_selection.service_selector(bounded)
        except Exception as error:  # noqa: BLE001 - no selection: every authorized tool is offered
            logger.warning("Tool selection unavailable: %s", error.__class__.__name__)
    return await asyncio.to_thread(
        toolset_selection.choose_toolset,
        objective,
        candidates,
        selector,
        timeout_seconds=config.settings.tool_selection_timeout_seconds,
        sticky_tool_ids=toolset_store.sticky_tool_ids(previous),
        widened_tool_ids=previous.widened_tool_ids if previous is not None else (),
    )


def _record_chat_toolset(
    db: Session, user: models.User, prepared: PreparedStep, entries, on_widen: Callable[[tuple[str, ...]], None]
) -> list:
    """Store the message's effective toolset and return chat's ``request_tools`` tool, if anything was left out."""
    if prepared.toolset is None:
        return []
    # Plain values only: request_tools runs on a worker thread, where touching the
    # session-bound user (expired by the per-message commit, JAN-336) would query.
    task_id, step_id, user_id = prepared.task.task_id, prepared.step.step_id, user.id
    toolset_store.save(db, user_id, task_id, step_id, "chat", prepared.toolset)

    def widen(tool_ids: tuple[str, ...]) -> None:
        on_widen(tool_ids)
        with database.exclusive_session(db):  # other tools of this reply may be running
            toolset_store.add_widened(db, user_id, task_id, step_id, tool_ids)

    widen_tool = toolset_selection.build_widen_tool(
        prepared.toolset,
        entries,
        on_widen=widen,
        injection_suspected=prepared.trace.injection_suspected,
    )
    return [widen_tool] if widen_tool is not None else []


def _widen_reply(offered: OfferedTools, block_turn: ui_blocks.UIBlockTurn, tool_ids: tuple[str, ...]) -> None:
    """Offer the running reply the toolboxes ``request_tools`` asked for (called on the tool's worker thread)."""
    block_turn.offered_tool_names |= frozenset(offered.add(tool_ids))


#: Added to the model's copy of a spoken message; never stored.
_VOICE_NOTE = (
    "(The user is talking to you by voice and hears your reply read aloud. Answer in short, "
    "natural spoken sentences: no markdown, tables, code blocks, lists, links or emoji.)"
)


#: The same for a message from Telegram, which shows plain text only.
_TELEGRAM_NOTE = (
    "(The user writes from Telegram and reads your reply there as plain text. Keep it short, without markdown, "
    "tables or code blocks.)"
)


def _with_thread_overview(
    db: Session, conversation: models.Conversation, prepared: PreparedStep, model_msg: str, user_id: int
) -> str:
    """Return the main chat's model message with its threads and the work finished lately in front.

    Both are untrusted reads. The finished work is the fading part of the active memory
    (``services/chat_episodes.py``): done threads and finished subjects, one line each.
    """
    if not conversation.is_main:
        return model_msg
    if chat_episodes.sync_threads(db, user_id):
        chat_episodes.start_writing(user_id)
    parts = []
    if (block := chat_threads.overview(db, user_id)) is not None:
        parts.append(f"The current state of the open threads:\n{block}")
    if (block := chat_episodes.prompt_block(db, user_id, utcnow())) is not None:
        parts.append(f"{_FINISHED_WORK_NOTE}\n{block}")
    if not parts:
        return model_msg
    prepared.trace.record(TurnToolCall("threads", "threads_overview", True))
    return "\n\n".join([*parts, model_msg])


def _with_work_steps(conversation: models.Conversation, prepared: PreparedStep, model_msg: str) -> str:
    """Return a thread's model message with its approach and steps in front, an untrusted read."""
    block = work_steps.prompt_block(conversation)
    if block is None:
        return model_msg
    prepared.trace.record(TurnToolCall(chat_threads.TOOL_ID, "work_steps", True))
    return f"Your approach and steps here, with the number of finished steps:\n{block}\n\n{model_msg}"


def _keep_main_chat_quick(turn_control: TurnControl, conversation: models.Conversation, prepared: PreparedStep) -> None:
    """Have the main chat's model reminded to start a thread once its reply takes more than a quick step."""
    if conversation.is_main and chat_threads.TOOL_ID in prepared.tool_ids_by_name.values():
        turn_control.remind(bigger_than_quick)


#: Stands over the lines of finished work in the main chat's model message.
_FINISHED_WORK_NOTE = (
    "Work finished lately, one line each (search_history finds older work, open_history shows the original):"
)

#: What the model reads as the message when a thread starts on its task (``conversations.brief``).
_START_TASK = "(Start working on the task of this thread now.)"

#: The same after the user answered an approval request whose reply had already ended.
_GO_ON = "(Go on now that the user answered your approval request.)"


@dataclass(frozen=True)
class _Ask:
    """What a turn answers."""

    #: What the model reads as the message.
    text: str
    #: What Janus is asked to do; for a thread's task that is not something the user wrote.
    objective: str
    #: The user's own words, ``""`` for a thread's task.
    said: str
    #: The stored message it answers; a new message has none yet, a task never.
    message_id: int | None = None
    #: It arrived just now and is stored with the turn.
    is_new: bool = False
    #: The files that came with it, as the model gets them; for a thread's task those of the message it came from.
    attachments: tuple[MessageAttachment, ...] = ()

    @property
    def headline(self) -> str:
        """What it is about, for the small helpers that never see the files."""
        files = chat_attachments.names_note(attachment.name for attachment in self.attachments)
        return "\n".join(filter(None, [self.objective, files]))


def _note_attached_documents(prepared: PreparedStep, history: list[HistoryTurn], ask: _Ask) -> None:
    """Record the documents the model reads in this turn like untrusted reads, so a flagged one has its consequences."""
    shown = [attachment for turn in history[-REPLAY_MAX_TURNS:] for attachment in turn.attachments]
    for attachment in (*shown, *ask.attachments):
        if attachment.document is not None:
            tool_id = chat_attachments.TOOL_ID
            prepared.trace.record(TurnToolCall(tool_id, tool_id, True, attachment.rules))


def _with_approval_outcomes(
    db: Session, conversation_id: int, message: str, prepared: PreparedStep
) -> chat_approvals.Outcomes:
    """``message`` with what became of the calls the user answered late; results from outside count as read now."""
    outcomes = chat_approvals.with_outcomes(db, conversation_id, message)
    for tool_id, tool_name, rules in outcomes.untrusted:
        prepared.trace.record(TurnToolCall(tool_id, tool_name, True, rules))
    return outcomes


def _next_ask(
    db: Session,
    conversation: models.Conversation | None,
    inbound: page_context.MessageFrame,
    history: list[HistoryTurn],
    files: list[models.ChatAttachment],
) -> _Ask | None:
    """What ``inbound`` asks for, or ``None`` for a ``continue`` frame where nothing waits for a reply.

    ``files`` are the user's attachments named in ``inbound``. A ``continue`` frame
    answers the last message if the user wrote it, else a new thread's task, else
    what the user answered to an approval request (``services/chat_approvals.py``).
    """
    if not inbound.continues:
        text = inbound.text
        return _Ask(text, text, text, is_new=True, attachments=chat_attachments.for_model(files))
    if conversation is None:
        return None
    last = (
        db.query(models.ConversationMessage)
        .filter(models.ConversationMessage.conversation_id == conversation.id)
        .order_by(models.ConversationMessage.id.desc())
        .first()
    )
    if last is None:
        if not conversation.brief:
            return None
        parent_files = chat_attachments.of_parent_message(db, conversation)
        return _Ask(_START_TASK, conversation.brief, "", attachments=chat_attachments.for_model(parent_files))
    if last.role != models.MessageRole.USER:
        return _Ask(_GO_ON, _GO_ON, "") if chat_approvals.has_outcomes(db, conversation.id) else None
    text, attached = last.content, chat_attachments.for_model(last.attachments)
    if history and not history[-1].assistant:
        waiting = history.pop()  # with the messages added to it
        text, attached = waiting.user, waiting.attachments
    return _Ask(text, text, text, last.id, attachments=attached)


def _store_ask(
    db: Session,
    conversation_id: int,
    conversation: models.Conversation,
    ask: _Ask,
    files: list[models.ChatAttachment],
) -> int | None:
    """Store a new message of the user; returns the id of the message the turn answers, ``None`` for a task."""
    if not ask.is_new:
        return ask.message_id
    record = models.ConversationMessage(
        conversation_id=conversation_id,
        role=models.MessageRole.USER,
        content=ask.said,
        # Explicit, so a steer stored during the turn always sorts after it.
        created_at=utcnow(),
        attachments=files,
    )
    db.add(record)
    conversation.done_at = None  # writing in a finished thread opens it again
    db.flush()
    return record.id


def _trusted_text(
    history: list[HistoryTurn], user_msg: str, control: TurnControl, before: str = ""
) -> Callable[[], str]:
    """What the user wrote in this conversation, read at every send: steers the turn read count too.

    ``before`` is the user's message in the main chat a thread came from.
    """
    typed = "\n".join([before, *(turn.user for turn in history if turn.user), user_msg])
    return lambda: "\n".join([typed, *(steer.text for steer in control.placed_steers())])


def _note_reply(
    db: Session,
    conversation: models.Conversation,
    reply: models.ConversationMessage,
    prepared: PreparedStep,
    *,
    watched: bool,
    is_last: bool,
) -> None:
    """A reply nobody watched marks its conversation as new; the main chat shows that of a thread.

    ``is_last``: nothing stopped the reply and no message waits, so a thread may be finished with it.
    """
    db.flush()  # gives the reply its id
    db.refresh(conversation, ["done_at", "planner_task_id"])  # the user may have closed it during the reply
    conversation.updated_at = datetime.now(UTC)
    conversation.unread = not watched and conversation.done_at is None
    if conversation.unread and conversation.parent_id is not None:
        conversation.reported_message_id = reply.id
    if is_last:
        finished = any(call.tool_name == FINISH_THREAD_TOOL_NAME for call in prepared.trace.calls)
        blocks = {block.block_type for block in reply.ui_blocks}
        thread_todos.after_reply(db, conversation, finished=finished, block_types=blocks)


async def _store_steers(db: Session, send, control: TurnControl, conversation_id: int) -> None:
    """Store each steer the running turn just read as a user message, and tell the client it was read."""
    for steer in control.drain_announcements():
        db.add(
            models.ConversationMessage(
                conversation_id=conversation_id,
                role=models.MessageRole.USER,
                content=steer.text,
                created_at=utcnow(),
            )
        )
        await send(chat_turn_control.steer_marker(steer.id, chat_turn_control.STEER_INLINE, steer.text))


def _pause_at_limit(block_turn: ui_blocks.UIBlockTurn, steps: int) -> str:
    """What ends a reply that ran out of steps: a note, and the question whether to go on when it can be shown."""
    asked = False
    if block_turn.available:
        question = {
            "type": chat_questions.REPLIES,
            "title": chat_turn_control.PAUSED_QUESTION,
            "options": [chat_turn_control.PAUSED_ANSWER],
        }
        try:
            block_turn.add(ui_blocks.validate_block(question))
            asked = True
        except ui_blocks.UIBlockError:
            pass  # the reply already holds all it may: the note says how to go on
    how = "" if asked else f' Write "{chat_turn_control.PAUSED_ANSWER}" and I go on.'
    return f"\n\n_I paused after {steps} steps.{how}_"


async def _send_ui_blocks(send, turn: ui_blocks.UIBlockTurn) -> None:
    """Stream the turn's UI blocks that were not sent yet (JAN-252)."""
    for frame in turn.drain_frames():
        await send(frame)


def _build_utility_llm(db: Session) -> llm_service.LLMService | None:
    """Build the utility-model service, reporting (not hiding) an unusable explicit choice."""
    try:
        return llm_service.build_llm_service(
            db, llm_service.model_choice_from_settings(db, "utility"), purpose="utility"
        )
    except llm_service.ModelUnavailableError as error:
        event_logger.log(models.EventType.ERROR, "ChatWebSocket", str(error))
        return None


@dataclass
class ChatTurn:
    """One message and its reply, from what was prepared for the model to what the model said."""

    ask: _Ask
    prepared: PreparedStep
    offered: OfferedTools
    block_turn: ui_blocks.UIBlockTurn
    #: What the model is sent: the user's words with this turn's notes.
    llm_user_msg: str
    outcomes: chat_approvals.Outcomes
    full_response: str = ""
    step_ends: plan_step_events.StepTextEnds = field(default_factory=plan_step_events.StepTextEnds)
    recorder: tool_call_events.ToolCallRecorder | None = None


class ChatSession:
    """One conversation's session: it takes messages from its inbox and answers them, turn by turn.

    A turn has three parts, each a method: :meth:`_prepare` (store the message, choose the tools, build what the
    model is sent), :meth:`_run` (stream the reply to the clients) and :meth:`_finish` (store the reply).
    """

    def __init__(self, client: ChatClient, user: models.User) -> None:
        """Open a database session for ``client``'s conversation; ``user`` arrives detached."""
        self.client = client
        self.tool_events = client.tool_events
        page_ui = client.page_ui
        self.conversation: models.Conversation | None = None
        self.conversation_id: int | None = None
        self.history: list[HistoryTurn] = []
        self.db = database.SessionLocal()
        # The authenticated user arrives detached; attach it to this handler's session
        # (without a query) so relationships load through the one session the socket uses.
        self.user = self.db.merge(user, load=False)
        # Everything this connection logs belongs to its user (JAN-272).
        self.owner_token = event_logger.bind_owner(self.user.id)
        self.surface_token = llm_usage.bind_surface("chat")  # usage accounting (JAN-408)
        self.inbox = ChatInbox(self.client)
        self.send = self.inbox.send
        # What needs a web page on the client: page actions, UI blocks and introspection.
        self.page_send = self.send if self.tool_events and page_ui else None

    async def serve(self, conversation_id: int | None) -> None:
        """Answer messages until nobody watches and none waits."""
        self.conversation_id = conversation_id
        try:
            if not await self._open():
                return

            while True:
                # End the session's transaction before waiting for the next message, so
                # an idle socket holds no pooled connection between turns (JAN-336): the
                # setup above only read, and every turn already committed its writes.
                # The session checks a connection out again on its next query.
                self.db.commit()
                # Plain text, or the {"type": "message", "text", "page_context"}
                # envelope with a sanitized page snapshot (JAN-250).
                raw_frame = self.carried_over.popleft() if self.carried_over else await self.inbox.receive()
                inbound = page_context.parse_message_frame(raw_frame)
                self.history = chat_condense.current_history(self.db, self.conversation, self.history)
                files = chat_attachments.owned(self.db, self.user.id, inbound.attachments)
                ask = _next_ask(self.db, self.conversation, inbound, self.history, files)
                if ask is None:
                    self.inbox.rest()
                    continue
                turn = await self._prepare(inbound, ask, files)
                await self._run(turn)
                await self._finish(turn)

        except WebSocketDisconnect:
            logger.info("WebSocket chat disconnected")
        except Exception as e:
            await _end_on_error(self.db, self.inbox, e)
        finally:
            await self.inbox.stop()
            event_logger.release_owner(self.owner_token)
            llm_usage.release_surface(self.surface_token)
            self.db.close()

    async def _open(self) -> bool:
        """Load the conversation and set up what every turn shares; ``False`` when it is not the user's."""
        if self.conversation_id is not None:
            self.conversation = ConversationService(self.db).get_conversation_for_user(
                self.conversation_id, self.user.id
            )
            if not self.conversation:
                await self.client.transport.close(code=status.WS_1008_POLICY_VIOLATION)
                return False

            # Before the first await, so a second socket joins this session instead of starting its own.
            self.inbox.register(self.user.id, self.conversation.id)

        stored_messages = []
        if self.conversation is not None:
            # Each turn keeps its reply's tool calls, so what a tool read earlier is still there.
            stored_messages, self.history = chat_condense.load(self.db, self.conversation)

            await self.inbox.greet(stored_messages[-1].id if stored_messages else None)

        # Chat and the small per-turn helpers (title, tool selection) may
        # each run on their own model (JAN-233). An unusable explicit choice
        # fails loudly: the chat model ends the connection with an error, the
        # utility model is reported in the event log and its helpers are
        # skipped -- neither ever falls back to the default model.
        self.chat_model_choice = llm_service.model_choice_from_settings(self.db, "chat")
        self.llm = llm_service.build_llm_service(self.db, self.chat_model_choice, purpose="chat")
        self.utility_llm = _build_utility_llm(self.db)
        self.catalog_capabilities = user_connected_capabilities(self.db, self.user)
        self.broker = ToolApprovalBroker(
            self.send if self.tool_events else None,
            user_id=self.user.id,
            timeout_seconds=config.settings.chat_tool_approval_timeout_seconds,
            on_always_allow=lambda entry: _remember_always_allow(self.user.id, entry),
        )
        self.ui_broker = UIActionBroker(self.page_send, timeout_seconds=config.settings.chat_ui_action_timeout_seconds)
        # Answers only on this, the user's own authenticated connection (JAN-283).
        self.introspection_broker = UIIntrospectionBroker(
            self.page_send, timeout_seconds=config.settings.chat_ui_action_timeout_seconds
        )
        self.turn_control = TurnControl()
        self.turn_control.on_stop(self.broker.stop_turn)
        self.inbox.start(self.broker, self.ui_broker, self.introspection_broker, control=self.turn_control)
        self.is_first_message = all(message.role == models.MessageRole.USER for message in stored_messages)
        self.message_index = len(self.history)
        self.carried_over = self.turn_control.carried_over

        return True

    async def _prepare(
        self, inbound: page_context.MessageFrame, ask: _Ask, files: list[models.ChatAttachment]
    ) -> ChatTurn:
        """Store the message, choose this turn's tools and build what the model is sent."""
        self.turn_control.begin_turn()
        self.broker.begin_turn()

        if self.conversation is None:
            self.conversation = models.Conversation(user_id=self.user.id)
            self.db.add(self.conversation)
            # Commit, never just flush: mutating tools write through a
            # second session (run_isolated_tool_mutation), which would
            # otherwise block on this session's open write transaction
            # ("database is locked" on SQLite) -- JAN-189.
            self.db.commit()
            self.inbox.register(self.user.id, self.conversation.id)
            await self.send(chat_frames.conversation(self.conversation.id).frame)
        else:
            # Deleted while the socket was idle (another tab): end with the notice.
            _require_conversation(self.db, self.conversation_id, self.user.id)
        # Read once: after a commit the instance is expired, and refreshing a deleted row would raise.
        self.conversation_id = self.broker.conversation_id = self.conversation.id

        shown_files = [AttachmentResponse.model_validate(row).model_dump() for row in files]
        user_message_id = _store_ask(self.db, self.conversation_id, self.conversation, ask, files)
        # Durable before the turn runs, so the user finds it when they leave and come back.
        _commit_turn(self.db, self.conversation_id, self.user.id)
        await self.inbox.begin_turn(user_message_id, inbound, shown_files)

        # Per-message plan step + authorized toolset (JAN-162/JAN-163): the
        # toolset is never cached across messages or reconnects. Chat is a
        # human-supervised surface: everything but the required-confirmation
        # entries is pre-confirmed, and those ask the user per call.
        self.message_index += 1
        task_id = f"chat-conversation-{self.conversation_id}"
        # Required tools the user switched Off in chat (JAN-306) are not
        # requested at all: not offered, not stubbed. Read per message so
        # a settings change applies from the next message on.
        # Rebuilt per message (JAN-343): the built-ins plus the user's offered remote MCP tools, so a
        # server or tool switched on or off in Settings applies from the next message on.
        adapter = RuntimeAdapter(self.db, self.user, registry=build_managed_registry(self.db, self.user))
        registry_entries = adapter.registry.entries()
        catalog_tool_ids = tuple(entry.id for entry in registry_entries)
        confirmation_by_tool_id = {entry.id: entry.confirmation for entry in registry_entries}
        chat_allowed = chat_allowed_tool_ids(TASK_MODE_ALLOWED_TOOL_IDS["chat"], adapter.registry)
        # Chat runs ``never``/``recommended`` tools freely; ``required`` ones go
        # through the per-call approval gate (JAN-254) unless the user switched
        # them to Always allow or chat to Allow all (JAN-359). Read per message,
        # so a settings change (or the card's Always allow) applies from the next one.
        preconfirmed_tool_ids = tool_policy.chat_preconfirmed_tool_ids(self.db, self.user.id, registry_entries)
        chat_withheld = tool_policy.chat_withheld_tool_ids(self.db, self.user.id, registry_entries)
        requested_tool_ids = tuple(tool_id for tool_id in catalog_tool_ids if tool_id not in chat_withheld)
        block_turn = ui_blocks.UIBlockTurn(
            available=self.page_send is not None, one_question=self.conversation.parent_id is not None
        )
        step_id = f"{task_id}::message-{self.message_index}"
        toolset = await _select_chat_toolset(
            self.db,
            self.user,
            adapter,
            task_id=task_id,
            step_id=step_id,
            objective="\n".join(
                part
                for part in (
                    toolset_selection.with_question(ask.headline, self.history[-1].assistant if self.history else ""),
                    _PAGE_OPEN_NOTE if inbound.page_context else "",
                )
                if part
            ),
            requested_tool_ids=requested_tool_ids,
            allowed_tool_ids=chat_allowed,
            granted_capabilities=self.catalog_capabilities,
            utility_llm=self.utility_llm,
        )
        prepared = adapter.prepare_step(
            task_id=task_id,
            step_id=step_id,
            objective=ask.headline or "Continue the conversation",
            requested_tool_ids=requested_tool_ids,
            task_mode="chat",
            allowed_tool_ids=chat_allowed,
            granted_capabilities=self.catalog_capabilities,
            confirmed_tool_ids=preconfirmed_tool_ids,
            approval_gate=self.broker.gate,
            turn_guard=self.turn_control.guard,
            page_actions=self.ui_broker.turn(inbound.page_context),
            ui_blocks=block_turn,
            ui_introspection=self.introspection_broker,
            conversation_id=self.conversation_id,
            # A failing tool answers ERROR to the model instead of ending
            # the turn, so Janus can say what went wrong (JAN-229).
            guard_tool_errors=True,
            # Delegated children run on the chat model.
            model_choice=self.chat_model_choice,
            toolset=toolset,
            build_left_out=True,
            # The user's own messages name whom Janus may message without a card (outbound_guard).
            trusted_text=_trusted_text(
                self.history,
                ask.said,
                self.turn_control,
                chat_threads.words_of_parent_message(self.db, self.conversation),
            ),
        )
        offered = OfferedTools(prepared.tools, prepared.left_out_tools)
        # An ``actions`` block may only name tools this turn offers (JAN-252).
        block_turn.offered_tool_names = frozenset(prepared.tool_ids_by_name)
        offered.include(
            self.turn_control.guard(tool, toolset_selection.WIDEN_TOOL_NAME, prepared.call_log)
            for tool in _record_chat_toolset(
                self.db, self.user, prepared, registry_entries, partial(_widen_reply, offered, block_turn)
            )
        )
        # The snapshot is untrusted data for this turn only: never stored,
        # never in the history or objective (JAN-250).
        llm_user_msg = _with_page_context(prepared, ask.text, inbound.page_context)
        llm_user_msg = _with_thread_overview(self.db, self.conversation, prepared, llm_user_msg, self.user.id)
        llm_user_msg = _with_work_steps(self.conversation, prepared, llm_user_msg)
        _keep_main_chat_quick(self.turn_control, self.conversation, prepared)
        llm_user_msg = chat_questions.with_skipped(self.db, self.conversation_id, llm_user_msg)
        llm_user_msg = mail_cards.with_outcomes(self.db, self.conversation_id, llm_user_msg)
        llm_user_msg = tool_undo.with_outcomes(self.db, self.conversation_id, llm_user_msg)
        llm_user_msg = thread_handovers.with_moved(self.db, self.conversation, llm_user_msg)
        outcomes = _with_approval_outcomes(self.db, self.conversation_id, llm_user_msg, prepared)
        llm_user_msg = outcomes.message
        # Untrusted results replayed from earlier turns count as read in this one (a draft automation's label).
        for call in chat_history.replayed_untrusted_reads(self.history):
            prepared.trace.record(TurnToolCall(call.tool_id or call.name, call.name, True))
        _note_attached_documents(prepared, self.history, ask)
        if inbound.voice:
            llm_user_msg = f"{llm_user_msg}\n\n{_VOICE_NOTE}"
        elif inbound.telegram:
            llm_user_msg = f"{llm_user_msg}\n\n{_TELEGRAM_NOTE}"

        await self.send(
            chat_frames.tool_selection(
                {
                    "task_id": prepared.task.task_id,
                    "step_id": prepared.step.step_id,
                    "tools": [
                        {"id": entry.id, "confirmation": confirmation_by_tool_id.get(entry.id, "never")}
                        for entry in prepared.selection.entries
                    ],
                    "denied": [{"tool_id": denial.tool_id, "reason": denial.reason} for denial in prepared.denials],
                    # What the brain selected for this message and why (JAN-300).
                    "toolset": toolset_selection.trace_payload(prepared.toolset),
                }
            ).frame
        )

        return ChatTurn(ask, prepared, offered, block_turn, llm_user_msg, outcomes)

    async def _run(self, turn: ChatTurn) -> None:
        """Stream the reply to the clients and gather what is kept of it."""
        ask, prepared, offered, block_turn, llm_user_msg = (
            turn.ask,
            turn.prepared,
            turn.offered,
            turn.block_turn,
            turn.llm_user_msg,
        )
        full_response = ""
        step_ends = plan_step_events.StepTextEnds()
        await self.send(chat_frames.start().frame)
        recorder = tool_call_events.ToolCallRecorder(
            {**prepared.tool_ids_by_name, **prepared.left_out_ids_by_name}, self.broker.decisions
        )
        # Re-rendered per message, so an approved character-state change (JAN-301) applies from the next one.
        agent_system_prompt = _build_janus_system_prompt(
            self.db,
            self.user,
            self.conversation,
            can_start_threads=chat_threads.TOOL_ID in prepared.tool_ids_by_name.values(),
        )
        step_limit = StepLimit(config.settings.chat_max_steps)
        reply_stream = self.llm.stream_agent_chat(
            agent_system_prompt,
            offered.current(),
            self.history,
            llm_user_msg,
            message_formatter=self.turn_control.format_scratchpad,
            offered=offered,
            attachments=ask.attachments,
            step_limit=step_limit,
        )
        async for token in chat_turn_control.stoppable(reply_stream, self.turn_control):
            await _store_steers(self.db, self.send, self.turn_control, self.conversation_id)
            if token.lstrip().startswith(chat_replies.CHAT_STREAM_ERROR_PREFIX):
                raise RuntimeError(token)
            if token.startswith(plan_step_events.PLAN_EVENT_PREFIX):
                # The turn's step timeline (JAN-316): live only, never reply text.
                step_ends.observe(token, full_response)
                if self.tool_events:
                    await self.send(token)
                continue
            if recorder.observe_history(token):
                # What the model saw of a finished call, kept for later turns; never sent to the client.
                continue
            if token.startswith(tool_call_events.TOOL_EVENT_PREFIX):
                frame = recorder.observe(token)
                if frame is not None and self.tool_events:
                    await self.send(frame)
                    started = tool_call_events.parse_marker(frame)
                    if started is not None and started.phase == tool_call_events.PHASE_START:
                        # An approval request or a page action for this call may now follow it.
                        self.broker.note_started(started.call_id)
                        self.ui_broker.note_started(started.call_id, started.tool_name, started.args)
                    else:
                        # A render_ui call's block follows its terminal tool event. The tool runs on a
                        # worker thread, so its block can already be queued when the start event arrives.
                        await _send_ui_blocks(self.send, block_turn)
                continue
            await self.send(token)
            if not tool_call_events.is_tool_protocol_frame(token):
                full_response += token
        await _store_steers(self.db, self.send, self.turn_control, self.conversation_id)
        if self.turn_control.stopped:
            await self.send(chat_turn_control.STOPPED_NOTE)
            full_response += chat_turn_control.STOPPED_NOTE
            await self.send(chat_frames.stopped().frame)
        elif step_limit.reached:
            note = _pause_at_limit(block_turn, step_limit.steps)
            await self.send(note)
            full_response += note
        for steer in self.turn_control.end_turn():
            # Not reached by this turn: it runs as the next message, announced as such.
            self.carried_over.append(json.dumps({"type": "steer", "id": steer.id, "text": steer.text}))
        # Plain assistant text, so every client shows it and it is kept
        # with the conversation; the user's own input is never scanned.
        await _send_ui_blocks(self.send, block_turn)
        notice = _safety_notice(prepared)
        if notice:
            await self.send(notice)
            full_response += notice

        turn.full_response, turn.step_ends, turn.recorder = full_response, step_ends, recorder

    async def _finish(self, turn: ChatTurn) -> None:
        """Store the reply with its tool calls and blocks, end the turn and name a new conversation."""
        ask, prepared, block_turn, outcomes = turn.ask, turn.prepared, turn.block_turn, turn.outcomes
        full_response, step_ends, recorder = turn.full_response, turn.step_ends, turn.recorder
        assert recorder is not None  # set by _run
        assistant_record = models.ConversationMessage(
            conversation_id=self.conversation_id,
            role=models.MessageRole.ASSISTANT,
            content=full_response,
            step_ends=step_ends.offsets or None,
        )
        recorder.attach_to(assistant_record)
        block_turn.attach_to(assistant_record)
        self.db.add(assistant_record)
        # Images generate_image stored this turn now belong to this reply (JAN-253).
        image_store.attach_turn_images(self.db, block_turn.blocks(), assistant_record, self.user.id)
        _require_conversation(self.db, self.conversation_id, self.user.id)
        is_last = not (self.turn_control.stopped or self.carried_over)
        _note_reply(self.db, self.conversation, assistant_record, prepared, watched=self.inbox.watched, is_last=is_last)
        chat_approvals.tell(self.db, self.conversation_id, outcomes.ids)
        # The reply, its tool calls, and its UI blocks are durable before __END__, so a client
        # that reloads the conversation right after the turn sees them; the
        # title below is best-effort and commits later.
        _commit_turn(self.db, self.conversation_id, self.user.id)
        if prepared.trace.sources:
            await self.send(
                chat_frames.turn_sources([asdict(source) for source in prepared.trace.sources.values()]).frame
            )
        await self.send(chat_frames.end().frame)
        self.inbox.end_turn(assistant_record.id)

        if self.is_first_message and not self.conversation.title:
            try:
                if self.utility_llm is None:
                    raise RuntimeError("utility model unavailable")
                self.conversation.title = await self.utility_llm.generate_conversation_title(ask.headline)
            except Exception:
                self.conversation.title = (ask.said or ask.headline)[:60].strip() or "New Conversation"

        _commit_turn(self.db, self.conversation_id, self.user.id)

        self.is_first_message = False
        # A thread's task is in the system prompt; the user wrote nothing that belongs in the history.
        turn_text = "\n\n".join(filter(None, [ask.said, *(steer.text for steer in self.turn_control.placed_steers())]))
        self.history.append(
            HistoryTurn(
                turn_text,
                full_response,
                chat_history.stored_tool_calls(assistant_record.tool_calls),
                ask.attachments,
            )
        )
        chat_condense.start(self.conversation)


async def ws_chat(
    websocket: WebSocket,
    conversation_id: int | None = None,
    tool_events: bool = False,
    page_ui: bool = True,
    resume: bool = False,
    user: models.User | None = Depends(security.get_websocket_user_or_none),
):
    """Stream interactive chat responses through the plan-driven task runtime.

    The handshake's DB session is closed before the socket opens; the handler works in
    its one own session for the socket's lifetime (JAN-336).

    ``?tool_events=1`` opts the client into the structured ``__TOOL_EVENT__``
    frames (JAN-249), the ``__PLAN_EVENT__`` step timeline (JAN-316), the
    ``__TOOL_APPROVAL__`` requests (JAN-254), the
    ``__UI_ACTION__`` page actions (JAN-251), the ``__UI_BLOCK__`` blocks
    (JAN-252), and the ``__UI_INTROSPECT__`` requests (JAN-284); other clients
    never receive them, a confirmation-required tool answers
    ``BLOCKED`` for them instead of running unasked, and a page action, UI
    block, or introspection request errors. Tool calls and UI blocks
    are stored with the assistant message.

    ``&page_ui=0`` is for an opted-in client that has no web page (the iOS
    app): it keeps tool events, the step timeline and approval requests, while
    page actions, UI blocks and introspection requests error as they do for a
    client that did not opt in.

    Every conversation has one independent session. A socket that opens a conversation whose
    session is live joins it (``websocket/chat_inbox.py``); one that closes leaves the session
    working. ``&resume=1`` opts into ``__RESUME__`` and ``__USER_MESSAGE__``, which a client needs
    to show a conversation that went on without it.
    """
    await websocket.accept()
    if not user:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    client = ChatClient(WebSocketTransport(websocket), tool_events=tool_events, page_ui=page_ui, resume=resume)
    await serve_chat(client, user, conversation_id)


async def serve_chat(client: ChatClient, user: models.User, conversation_id: int | None) -> None:
    """Run the conversation's session for ``client``, or let it watch the session that is already live.

    Knows no WebSocket: ``client`` carries a :class:`~janus.websocket.chat_transport.ChatTransport`, so a
    browser, a thread without a browser and the linked Telegram chat are served alike. ``user`` arrives
    detached from any database session.
    """
    if await _join_live_session(client, user.id, conversation_id):
        return

    await ChatSession(client, user).serve(conversation_id)


def register_chat_websocket(api) -> None:
    """Register the chat WebSocket endpoint on an app."""
    api.websocket("/ws/chat")(ws_chat)
