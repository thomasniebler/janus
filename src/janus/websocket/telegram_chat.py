"""Chat with Janus over the user's own Telegram bot.

The linked Telegram chat is one more window on ordinary conversations: :class:`TelegramSocket` stands in for a
browser's WebSocket, so a message runs through :func:`~janus.websocket.chat.ws_chat` with the same session, tools
and approvals as in the app, and joins the live session of a conversation that is open there.

:class:`TelegramChats` is the bridge ``telegram_service`` calls from its polling thread. It only accepts what that
service took from the linked chat, and hands everything to the app's event loop. A socket leaves once its own
messages are answered; replies to messages written in the app are not repeated in Telegram.

See ``docs/docs/tech-spec/background-workers-runtime.md#telegram-chat``.
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
import secrets
from collections import OrderedDict
from dataclasses import dataclass

from fastapi import WebSocketDisconnect, status
from starlette.websockets import WebSocketState

from janus import database, models
from janus.services import chat_questions, live_chats, telegram_service
from janus.services.conversation_service import ConversationService
from janus.services.tool_approval import TOOL_APPROVAL_FRAME_TYPE, TOOL_APPROVAL_PREFIX
from janus.websocket.chat import ws_chat
from janus.websocket.chat_inbox import RESUME_PREFIX, USER_MESSAGE_PREFIX, ChatInbox
from janus.websocket.chat_turn_control import STEER_NEXT, STEERED_PREFIX

logger = logging.getLogger("janus")

#: Characters per Telegram message; its limit counts an emoji as two, so this stays below it.
MAX_PART_CHARS = 3500
#: Messages that may wait for their reply; below the session's own limit, which would end it.
MAX_WAITING = 5
#: Approval requests remembered per user; an older one can only be answered in the app.
MAX_APPROVALS = 50
TYPING_SECONDS = 5.0
SEND_RETRY_SECONDS = 2.0

_ALLOW, _DENY = "allow:", "deny:"
_CONVERSATION_PREFIX = "__CONVERSATION_ID__:"
_ERROR_PREFIX = "__ERROR__:"
_CONTROL_PREFIXES = (
    "__START__",
    "__STOPPED__",
    "__TOOL_",
    "__PLAN_EVENT__:",
    "__UI_",
    STEERED_PREFIX,
    USER_MESSAGE_PREFIX,
)

_HELP = (
    "Write or send a voice message to chat with Janus.\n\n"
    "/new starts a new chat\n"
    "/stop stops the current reply\n\n"
    "Reply to a message with an “Answer here” button to answer in that chat."
)


def split_text(text: str, size: int = MAX_PART_CHARS) -> list[str]:
    """``text`` in parts of at most ``size`` characters, cut at a paragraph, line or word where possible."""
    parts = []
    rest = text.strip()
    while len(rest) > size:
        cut = next((at for mark in ("\n\n", "\n", " ") if (at := rest.rfind(mark, size // 2, size)) > 0), size)
        parts.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip()
    return [*parts, rest] if rest else parts


@dataclass(frozen=True)
class _Outgoing:
    text: str
    buttons: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class _Approval:
    conversation_id: int
    call_id: str


class TelegramSocket:
    """The linked chat as a chat client: what ``ws_chat`` and ``ChatInbox`` use of a WebSocket."""

    def __init__(self, chats: TelegramChats, user_id: int, conversation_id: int | None) -> None:
        """Open for ``conversation_id``, or for a new conversation."""
        self._chats = chats
        self.user_id = user_id
        self.conversation_id = conversation_id
        self.client_state = self.application_state = WebSocketState.CONNECTED
        #: Own messages without a reply so far.
        self.waiting = 0
        self._inbound: asyncio.Queue[str | None] = asyncio.Queue()
        self._outbox: asyncio.Queue[_Outgoing | None] = asyncio.Queue()
        self._reply: list[str] = []
        #: The running turn answers a message written elsewhere.
        self._foreign = False

    @property
    def is_open(self) -> bool:
        """Whether it still takes messages."""
        return self.application_state == WebSocketState.CONNECTED

    def push(self, text: str) -> None:
        """Hand a message of the user to the session."""
        self.waiting += 1
        self._inbound.put_nowait(json.dumps({"type": "message", "text": text, "input_mode": "telegram"}))

    def push_stop(self) -> None:
        """Stop the running reply."""
        self._inbound.put_nowait(json.dumps({"type": "stop"}))

    def leave(self) -> None:
        """Take no more messages; what is still to be sent goes out."""
        if self.is_open:
            self.client_state = self.application_state = WebSocketState.DISCONNECTED
            self._inbound.put_nowait(None)
            self._outbox.put_nowait(None)

    # -- the WebSocket the session sees -----------------------------------------

    async def accept(self) -> None:
        """Nothing to negotiate."""

    async def close(self, code: int = status.WS_1000_NORMAL_CLOSURE) -> None:
        """The session ended."""
        self.leave()

    async def receive_text(self) -> str:
        """The next frame; the socket disconnects once its messages are answered."""
        frame = await self._inbound.get()
        if frame is None:
            raise WebSocketDisconnect(status.WS_1000_NORMAL_CLOSURE)
        return frame

    async def send_text(self, frame: str) -> None:
        """Take one frame of the session; never waits for Telegram."""
        if not self.is_open:
            raise WebSocketDisconnect(status.WS_1000_NORMAL_CLOSURE)
        if frame.startswith(_CONVERSATION_PREFIX):
            self.conversation_id = int(frame[len(_CONVERSATION_PREFIX) :])
            self._chats.started(self)
        elif frame.startswith(RESUME_PREFIX):
            state = json.loads(frame[len(RESUME_PREFIX) :])
            self._foreign = bool(state["running"])
            if state["error"]:
                self.say(f"The last reply in this chat failed: {state['error']}")
        elif frame.startswith(_ERROR_PREFIX):
            lost, self.waiting = self.waiting > 1, 0
            self.say(f"That did not work: {html.unescape(frame[len(_ERROR_PREFIX) :])}")
            if lost:
                self.say("Please send your later messages again.")
        elif frame == "__END__":
            self._finish_turn()
        elif frame.startswith(USER_MESSAGE_PREFIX):
            self._foreign = True
        elif frame.startswith(STEERED_PREFIX):
            self._foreign = self._foreign or json.loads(frame[len(STEERED_PREFIX) :])["mode"] == STEER_NEXT
        elif frame.startswith(TOOL_APPROVAL_PREFIX):
            if not self._foreign:
                self._flush_reply()  # what Janus said before it asks
                self._ask(json.loads(frame[len(TOOL_APPROVAL_PREFIX) :]))
        elif not frame.startswith(_CONTROL_PREFIXES) and not self._foreign:
            self._reply.append(frame)

    def _finish_turn(self) -> None:
        if self._foreign:
            self._foreign = False
            return
        self._flush_reply()
        self.waiting = max(0, self.waiting - 1)
        if not self.waiting:
            self.leave()

    def _flush_reply(self) -> None:
        text, self._reply = "".join(self._reply), []
        self.say(text)

    def _ask(self, request: dict) -> None:
        arguments = json.dumps(request["args"], ensure_ascii=False, indent=2)
        text = f"May I do this? {request['display_name']}\n\n{arguments}"
        if request["args_truncated"] or len(text) > MAX_PART_CHARS or self.conversation_id is None:
            self.say(f"“{request['display_name']}” needs your approval, but is too long to show here. Open Janus.")
            return
        token = self._chats.remember_approval(self.user_id, _Approval(self.conversation_id, str(request["call_id"])))
        self._outbox.put_nowait(_Outgoing(text, (("Approve", _ALLOW + token), ("Deny", _DENY + token))))

    # -- to Telegram -------------------------------------------------------------

    def say(self, text: str) -> None:
        """Send ``text`` to the user, in as many messages as it needs."""
        for part in split_text(text):
            self._outbox.put_nowait(_Outgoing(part))

    async def deliver(self) -> None:
        """Send what is waiting, in order, and show "typing" while Janus works; ends after :meth:`leave`."""
        while True:
            try:
                item = await asyncio.wait_for(self._outbox.get(), TYPING_SECONDS if self.waiting else None)
            except TimeoutError:
                await asyncio.to_thread(_call_bot, self.user_id, telegram_service.send_typing)
                continue
            if item is None:
                return
            for _attempt in range(2):
                if await asyncio.to_thread(_send, self.user_id, item):
                    break
                await asyncio.sleep(SEND_RETRY_SECONDS)
            else:
                logger.warning("A chat message for user %s did not reach Telegram", self.user_id)


def _call_bot(user_id: int, call, *args, **kwargs) -> bool:
    """Run one Telegram call for the user's bot in a session of its own; returns whether it worked."""
    with database.SessionLocal() as db:
        bot = db.query(models.TelegramBot).filter(models.TelegramBot.user_id == user_id).first()
        if bot is None or not bot.chat_id:
            return True  # disconnected meanwhile: nobody to tell
        try:
            call(bot, *args, **kwargs)
        except telegram_service.TelegramError as error:
            logger.info("Telegram call for user %s failed: %s", user_id, error)
            return False
        return True


def _send(user_id: int, item: _Outgoing) -> bool:
    return _call_bot(user_id, telegram_service.send_text, item.text, list(item.buttons))


class TelegramChats:
    """The open Telegram sockets of every user; :class:`telegram_service.ChatBridge` for the polling threads."""

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        """Run every chat on ``loop``, the app's event loop."""
        self._loop = loop
        self._sockets: set[TelegramSocket] = set()
        #: The socket whose conversation has no id yet, by user: the next message belongs to it as well.
        self._starting: dict[int, TelegramSocket] = {}
        self._approvals: OrderedDict[str, tuple[int, _Approval]] = OrderedDict()
        self._tasks: set[asyncio.Task[object]] = set()

    # -- called from the polling threads -----------------------------------------

    def message(self, user_id: int, text: str, *, conversation_id: int | None = None) -> None:
        """The user wrote ``text`` in the linked chat."""
        self._loop.call_soon_threadsafe(self._on_message, user_id, text, conversation_id)

    def button(self, user_id: int, data: str, callback_id: str, message_id: int | None) -> None:
        """The user pressed a button in the linked chat."""
        self._loop.call_soon_threadsafe(self._on_button, user_id, data, callback_id, message_id)

    # -- on the event loop --------------------------------------------------------

    def _spawn(self, work) -> None:
        task = self._loop.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _tell(self, user_id: int, text: str) -> None:
        self._spawn(asyncio.to_thread(_send, user_id, _Outgoing(text)))

    def _on_message(self, user_id: int, text: str, conversation_id: int | None) -> None:
        command = text.split(maxsplit=1)[0].split("@", 1)[0].lower()
        if command in ("/start", "/help"):
            self._tell(user_id, _HELP)
        elif command == "/new":
            self._starting.pop(user_id, None)
            self._move_to(user_id, None)
            self._tell(user_id, "New chat. What is it about?")
        elif command == "/stop":
            self._stop(user_id)
        else:
            self._chat(user_id, text, conversation_id)

    def _stop(self, user_id: int) -> None:
        starting = self._starting.get(user_id)
        if starting is not None:
            starting.push_stop()
            return
        current = self._current(user_id)
        session = live_chats.get(user_id, current) if current is not None else None
        if session is None or session.activity is None:
            self._tell(user_id, "Nothing is running.")
        else:
            session.request_stop()

    def _chat(self, user_id: int, text: str, answered: int | None) -> None:
        if answered is not None and self._title_of(user_id, answered) is not None:
            self._starting.pop(user_id, None)
            self._move_to(user_id, answered)
        socket = self._starting.get(user_id)
        if socket is None or not socket.is_open:
            target = self._current(user_id)
            socket = next(
                (
                    one
                    for one in self._sockets
                    # One that left still sends its last reply, but reads nothing any more.
                    if one.is_open and target is not None and (one.user_id, one.conversation_id) == (user_id, target)
                ),
                None,
            )
            if socket is None:
                socket = self._open(user_id, target)
        if socket.waiting >= MAX_WAITING:
            self._tell(user_id, "I am still working on your earlier messages. Please send this again in a moment.")
            return
        socket.push(text)

    def _open(self, user_id: int, conversation_id: int | None) -> TelegramSocket:
        socket = TelegramSocket(self, user_id, conversation_id)
        self._sockets.add(socket)
        if conversation_id is None:
            self._starting[user_id] = socket
        self._spawn(self._serve(socket))
        return socket

    async def _serve(self, socket: TelegramSocket) -> None:
        """Run or join the conversation's session until it needs this task no more."""
        self._spawn(self._deliver(socket))
        with database.SessionLocal() as db:
            user = db.get(models.User, socket.user_id)
            if user is not None:
                db.expunge(user)
        try:
            await ws_chat(
                socket, conversation_id=socket.conversation_id, tool_events=True, page_ui=False, resume=True, user=user
            )
        except Exception:  # the user must hear about it; ws_chat reports its own failures
            logger.exception("Telegram chat of user %s failed", socket.user_id)
        if socket.is_open:
            if socket.waiting:
                socket.say("That did not work. Please send it again.")
            socket.leave()

    async def _deliver(self, socket: TelegramSocket) -> None:
        try:
            await socket.deliver()
        finally:
            self._forget(socket)

    def _forget(self, socket: TelegramSocket) -> None:
        self._sockets.discard(socket)
        if self._starting.get(socket.user_id) is socket:
            del self._starting[socket.user_id]

    def started(self, socket: TelegramSocket) -> None:
        """A socket's new conversation got its id: the linked chat stays in it."""
        if self._starting.get(socket.user_id) is socket:
            del self._starting[socket.user_id]
            self._move_to(socket.user_id, socket.conversation_id)

    # -- where the linked chat is ---------------------------------------------------

    @staticmethod
    def _title_of(user_id: int, conversation_id: int) -> str | None:
        """The title of the user's own conversation; ``None`` when it is not theirs or gone."""
        with database.SessionLocal() as db:
            conversation = ConversationService(db).get_conversation_for_user(conversation_id, user_id)
            return None if conversation is None else conversation.title or "this chat"

    def _current(self, user_id: int) -> int | None:
        with database.SessionLocal() as db:
            current = (
                db.query(models.TelegramBot.conversation_id).filter(models.TelegramBot.user_id == user_id).scalar()
            )
        return current if current is not None and self._title_of(user_id, current) is not None else None

    @staticmethod
    def _move_to(user_id: int, conversation_id: int | None) -> None:
        with database.SessionLocal() as db:
            db.query(models.TelegramBot).filter(models.TelegramBot.user_id == user_id).update(
                {models.TelegramBot.conversation_id: conversation_id}, synchronize_session=False
            )
            if conversation_id is not None:  # answering it here counts as opening it
                db.query(models.Conversation).filter(
                    models.Conversation.id == conversation_id, models.Conversation.unread.is_(True)
                ).update(
                    # ``updated_at`` orders the list; reading does not change it.
                    {models.Conversation.unread: False, models.Conversation.updated_at: models.Conversation.updated_at},
                    synchronize_session=False,
                )
            db.commit()

    # -- buttons ----------------------------------------------------------------------

    def remember_approval(self, user_id: int, approval: _Approval) -> str:
        """Keep an approval request under a short random token for its buttons."""
        token = secrets.token_urlsafe(12)
        self._approvals[token] = (user_id, approval)
        while len(self._approvals) > MAX_APPROVALS:
            self._approvals.popitem(last=False)
        return token

    def _on_button(self, user_id: int, data: str, callback_id: str, message_id: int | None) -> None:
        settled = None
        if data.startswith(telegram_service.OPEN_PREFIX):
            note = self._open_conversation(user_id, data[len(telegram_service.OPEN_PREFIX) :])
        elif data.startswith(telegram_service.ANSWER_PREFIX):
            settled = message_id
            note = self._answer_question(user_id, data[len(telegram_service.ANSWER_PREFIX) :])
        elif data.startswith((_ALLOW, _DENY)):
            allowed = data.startswith(_ALLOW)
            settled = message_id
            note = self._answer_approval(user_id, data.split(":", 1)[1], "approve" if allowed else "deny")
        else:
            return
        self._spawn(
            asyncio.to_thread(
                _call_bot, user_id, telegram_service.answer_button, callback_id, note, settled_message=settled
            )
        )

    def _open_conversation(self, user_id: int, raw_id: str) -> str:
        title = self._title_of(user_id, int(raw_id)) if raw_id.isdecimal() else None
        if title is None:
            return "This chat no longer exists."
        self._starting.pop(user_id, None)
        self._move_to(user_id, int(raw_id))
        return f"Your next message goes to: {title}"[:200]

    def _answer_question(self, user_id: int, data: str) -> str:
        """Skip a question (nothing is sent), or send the chosen answer to its conversation."""
        row_id, _, option = data.partition(":")
        with database.SessionLocal() as db:
            row = chat_questions.owned_question(db, user_id, int(row_id)) if row_id.isdecimal() else None
            if row is None:
                return "This question no longer exists."
            if row.answered_at is not None:
                return "You already answered this."
            conversation = row.message.conversation
            try:
                chosen = int(option) if option.isdecimal() else None
                text = None if chosen is None else chat_questions.answer_text(row.payload, chosen)
                chat_questions.settle(db, conversation, row.block_id, chosen)
            except chat_questions.QuestionError:
                return "This question no longer exists."
            conversation_id = int(conversation.id)
            if text is None:
                ConversationService(db).mark_read_for_user(conversation)
                return "Skipped."
        self._chat(user_id, text, conversation_id)
        return "Sent."

    def _answer_approval(self, user_id: int, token: str, decision: str) -> str:
        owner, approval = self._approvals.get(token, (None, None))
        if approval is None or owner != user_id:
            return "This no longer waits for an answer."
        del self._approvals[token]
        session = live_chats.get(user_id, approval.conversation_id)
        if not isinstance(session, ChatInbox) or not session.answer_approval(
            json.dumps({"type": TOOL_APPROVAL_FRAME_TYPE, "call_id": approval.call_id, "decision": decision}),
            approval.call_id,
        ):
            return "This no longer waits for an answer."
        return "Approved." if decision == "approve" else "Denied."


def bind_to_running_loop() -> None:
    """Serve Telegram chats on the app's event loop (called at startup)."""
    telegram_service.chat_bridge = TelegramChats(asyncio.get_running_loop())
