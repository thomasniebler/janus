"""The sockets of one chat session: reads them all, sends to them all, and outlives them.

Every conversation has its own session (one ``serve_chat`` loop), independent of every other. The
browser is only a viewer of it: a socket that opens the conversation while its session lives
:meth:`attaches <ChatInbox.attach>` to it, and a socket that closes just leaves. A turn in flight,
messages already sent and an approval card that still waits go on without a viewer; the session
ends when nobody watches and nothing is left to do.

A reader task per socket owns ``receive_text()``: ``tool_approval`` frames go to the session's
:class:`~janus.services.tool_approval.ToolApprovalBroker` (JAN-254), ``ui_action_result`` and
``ui_introspection_result`` frames to their brokers (JAN-251, JAN-284), ``stop`` and in-turn
``steer`` frames to the :class:`~janus.websocket.chat_turn_control.TurnControl`; every other
frame is queued as the next user message.

An attaching client gets the frames of the running turn so far, then the live ones. A client that
opted in (``resume=1``) first gets ``__RESUME__`` with the state it needs to line its transcript
up with them, and ``__USER_MESSAGE__`` for a message another socket sent. Requests to the page
(page actions, introspection) go to one web client only, are never replayed, and answer
``disconnected`` while no web page is attached.

The queue is bounded (:data:`MAX_QUEUED_MESSAGES`): a client that sends more messages than that
while a turn runs ends the session with 1008 instead of growing the backlog of LLM turns. A
server shutdown (close code 1012) ends the wait for approvals, so it is not held up by them; the
requests stay open (``services/chat_approvals.py``).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import uuid
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

from fastapi import WebSocketDisconnect, status

from janus.services import live_chats, page_context, plan_step_events, tool_call_events
from janus.services.tool_approval import TOOL_APPROVAL_FRAME_TYPE, TOOL_APPROVAL_PREFIX, ToolApprovalBroker
from janus.services.ui_actions import UI_ACTION_PREFIX
from janus.services.ui_blocks import UI_BLOCK_PREFIX
from janus.services.ui_introspection import UI_INTROSPECTION_PREFIX
from janus.websocket.chat_transport import ChatTransport
from janus.websocket.chat_turn_control import STEER_NEXT, TurnControl, steer_marker
from janus.websocket.closing import send_message_and_close

logger = logging.getLogger("janus")

#: User messages a client may queue while a turn is running; one more ends the session.
MAX_QUEUED_MESSAGES = 8

#: How long a worker thread waits for the event loop to take its message.
_POST_SECONDS = 10.0

RESUME_PREFIX = "__RESUME__:"
USER_MESSAGE_PREFIX = "__USER_MESSAGE__:"

_PAGE_REQUEST_PREFIXES = (UI_ACTION_PREFIX, UI_INTROSPECTION_PREFIX)
#: Frames only a client with tool events understands; blocks also need a web page.
_TOOL_EVENT_CLIENT_PREFIXES = (
    tool_call_events.TOOL_EVENT_PREFIX,
    plan_step_events.PLAN_EVENT_PREFIX,
    TOOL_APPROVAL_PREFIX,
)


class PageBroker(Protocol):
    """A broker whose requests only an attached web page can answer."""

    def handle_frame(self, raw: str) -> bool:
        """Consume ``raw`` if it is this broker's frame; return whether it was."""
        ...

    def close(self) -> None:
        """Answer everything waiting, and later requests, as disconnected."""
        ...

    def reopen(self) -> None:
        """Accept requests again: a page is attached."""
        ...


@dataclass(eq=False)
class ChatClient:
    """One client watching the session, with what it opted in to."""

    transport: ChatTransport
    tool_events: bool = False
    page_ui: bool = True
    resume: bool = False
    reader: asyncio.Task[None] | None = field(default=None, repr=False)

    @property
    def has_page(self) -> bool:
        """Whether the client can perform page actions and answer introspection."""
        return self.tool_events and self.page_ui

    def takes(self, frame: str) -> bool:
        """Whether the client opted in to ``frame``."""
        if frame.startswith(UI_BLOCK_PREFIX):
            return self.has_page
        return self.tool_events or not frame.startswith(_TOOL_EVENT_CLIENT_PREFIXES)


@dataclass
class _Turn:
    """The running turn: the message it answers and every frame sent since."""

    #: ``None`` for a thread's task, which is no stored message.
    user_message_id: int | None
    frames: list[str] = field(default_factory=list)


class ChatInbox:
    """Reads and serves the sockets of one chat session."""

    def __init__(self, client: ChatClient) -> None:
        """Start with ``client`` as the only one; call :meth:`start` to begin reading."""
        self._loop = asyncio.get_running_loop()
        self._clients = [client]
        self._joining = 0
        #: Waiting frames with who sent them; ``None`` for one from outside a socket.
        self._queue: deque[tuple[str, ChatClient | None]] = deque()
        self._wake = asyncio.Event()
        self._broker: ToolApprovalBroker | None = None
        self._control: TurnControl | None = None
        self._page_brokers: tuple[PageBroker, ...] = ()
        self._turn: _Turn | None = None
        #: Owner and conversation, once there is one.
        self.key: tuple[int, int] | None = None
        #: The client whose message the current turn answers: page requests go to it.
        self._speaker: ChatClient | None = client
        #: Id of the newest stored message, so a resuming client knows whether it missed one.
        self.last_message_id: int | None = None
        #: No more messages are taken; a socket that comes now starts a new session.
        self.ended = False
        #: Set while no reply runs and no message waits.
        self.idle = asyncio.Event()
        self.idle.set()

    # -- session -------------------------------------------------------------

    def start(self, broker: ToolApprovalBroker, *page_brokers: PageBroker, control: TurnControl | None = None) -> None:
        """Start reading, routing answers to the brokers and stop / steer frames to ``control``."""
        self._broker, self._page_brokers, self._control = broker, page_brokers, control
        broker.on_waiting_change = self._announce
        for client in self._clients:
            if client.reader is None:
                client.reader = asyncio.create_task(self._read(client))

    def register(self, user_id: int, conversation_id: int) -> None:
        """Let other sockets of the owner find this session."""
        self.key = (user_id, conversation_id)
        live_chats.register(user_id, conversation_id, self)

    async def greet(self, last_message_id: int | None) -> None:
        """Tell the first client which stored conversation it opened and where that stands."""
        self.last_message_id = last_message_id
        if self.key is None:
            return
        await self.send(f"__CONVERSATION_ID__:{self.key[1]}")
        for client in [client for client in self._clients if client.resume]:
            await self._send_to(client, self.resume_frame(live_chats.take_error(*self.key)))

    @property
    def activity(self) -> live_chats.Activity | None:
        """What the session is doing, for the conversation list."""
        if self._turn is None:
            return None
        return "approval" if self._broker is not None and self._broker.waiting else "running"

    def decide(self, call_id: str, decision: str) -> bool:
        """Answer an approval card from a worker thread (``live_chats.LiveChat.decide``)."""
        frame = json.dumps({"type": TOOL_APPROVAL_FRAME_TYPE, "call_id": call_id, "decision": decision})

        async def apply() -> bool:
            return self.answer_approval(frame, call_id)

        return asyncio.run_coroutine_threadsafe(apply(), self._loop).result(_POST_SECONDS)

    def answer_approval(self, frame: str, call_id: str) -> bool:
        """Apply the owner's ``tool_approval`` frame from outside a socket; whether ``call_id`` still waited."""
        return self._broker is not None and call_id in self._broker.waiting and self._broker.handle_frame(frame)

    @property
    def watched(self) -> bool:
        """Whether a client is attached (or attaching)."""
        return bool(self._clients or self._joining)

    def request_stop(self, *, drop_waiting: bool = False) -> None:
        """Stop the running reply, and with ``drop_waiting`` answer nothing that waits; safe from any thread."""
        with contextlib.suppress(RuntimeError):  # the session's loop is gone
            if drop_waiting:
                self._loop.call_soon_threadsafe(self._drop_waiting)
            if self._control is not None:
                self._loop.call_soon_threadsafe(self._control.request_stop)

    def _drop_waiting(self) -> None:
        self._queue.clear()
        if self._control is not None:
            self._control.drop_waiting()
        if self._turn is None:
            self.rest()

    def post(self, text: str, attachments: Sequence[str] = ()) -> bool:
        """Take a message of the user from outside a socket (``live_chats.LiveChat.post``)."""
        return asyncio.run_coroutine_threadsafe(self._post(text, attachments), self._loop).result(_POST_SECONDS)

    async def _post(self, text: str, attachments: Sequence[str]) -> bool:
        if self.ended:
            return False
        message: dict[str, object] = {"id": uuid.uuid4().hex, "text": text}
        if attachments:  # a running reply takes text only
            message["attachments"] = list(attachments)
        elif self._control is not None and self._control.handle_frame(json.dumps({"type": "steer", **message})):
            return True
        self._queue.append((json.dumps({"type": "message", **message}), None))
        self.idle.clear()
        self._wake.set()
        return True

    def _announce(self) -> None:
        if self.key is not None:
            live_chats.announce(self.key[0])

    async def begin_turn(
        self,
        user_message_id: int | None,
        message: page_context.MessageFrame,
        attachments: Sequence[dict[str, object]] = (),
    ) -> None:
        """Record the turn's frames from here on, and announce its message.

        A steer that runs as a message of its own is announced to every client as ``__STEERED__``,
        any other message to the clients that did not send it, with the files it carries (``attachments``).
        """
        self._turn = _Turn(user_message_id)
        self.idle.clear()
        self.last_message_id = user_message_id
        self._announce()
        if message.continues:
            return  # nobody wrote anything
        if message.steer_id is not None:
            frame, listeners = steer_marker(message.steer_id, STEER_NEXT, message.text), list(self._clients)
        else:
            said: dict[str, object] = {"id": message.message_id, "text": message.text}
            if attachments:
                said["attachments"] = list(attachments)
            frame = USER_MESSAGE_PREFIX + json.dumps(said)
            listeners = [client for client in self._clients if client.resume and client is not self._speaker]
        for client in listeners:
            await self._send_to(client, frame)

    def end_turn(self, last_message_id: int) -> None:
        """The reply is stored: a client that comes now reads it from the conversation."""
        self._turn = None
        self.last_message_id = last_message_id
        self.rest()
        self._announce()

    def rest(self) -> None:
        """Nothing runs any more; :attr:`idle` once no message waits either."""
        if not self._queue:
            self.idle.set()

    async def fail(self, message: str, *, keep: bool = True) -> None:
        """End the session with ``message``; with ``keep``, the next visit shows it when nobody watches now."""
        self.ended = True
        self._turn = None
        clients, self._clients = self._clients, []
        if keep and not clients and self.key is not None:
            live_chats.keep_error(*self.key, message)
        for client in clients:
            await send_message_and_close(client.transport, message, "chat")

    async def stop(self) -> None:
        """End the session: refuse what still waits and stop reading."""
        self.ended = True
        self._turn = None
        self.idle.set()
        if self.key is not None:
            live_chats.unregister(*self.key, self)
            self._announce()
        self._refuse_waiting()
        readers = [client.reader for client in self._clients if client.reader is not None]
        self._clients = []
        for reader in readers:
            reader.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await reader

    def _refuse_waiting(self) -> None:
        for broker in (self._broker, *self._page_brokers):
            if broker is not None:
                broker.close()

    # -- clients -------------------------------------------------------------

    async def attach(self, client: ChatClient) -> bool:
        """Serve ``client`` until it leaves; ``False`` when the session already ended."""
        if self.ended:
            return False
        self._joining += 1
        try:
            if not await self._catch_up(client):
                return True
        finally:
            self._joining -= 1
            self._wake.set()
        if self.ended:
            return False
        # No await since the last replayed frame, so the client misses none and sees none twice.
        self._clients.append(client)
        if client.has_page:
            self._speaker = client
            for broker in self._page_brokers:
                broker.reopen()
        client.reader = asyncio.create_task(self._read(client))
        with contextlib.suppress(asyncio.CancelledError):
            await client.reader
        return True

    async def _catch_up(self, client: ChatClient) -> bool:
        """Bring ``client`` up to the running turn; ``False`` when it left meanwhile."""
        try:
            while True:
                turn = self._turn
                if client.resume:
                    await client.transport.send_text(self.resume_frame())
                sent = 0
                while turn is not None and sent < len(turn.frames):
                    frame = turn.frames[sent]
                    sent += 1
                    if client.takes(frame) and not self._is_settled_approval(frame):
                        await client.transport.send_text(frame)
                if self._turn is turn:
                    return True
                # The turn ended (or the next began) while its frames went out: line up again.
        except Exception as error:  # noqa: BLE001 - the client left while catching up
            logger.info("Chat client left while catching up: %s", error)
            return False

    def resume_frame(self, error: str | None = None) -> str:
        """The ``__RESUME__`` frame: where the conversation stands for a client that just came."""
        turn = self._turn
        queued = [page_context.parse_message_frame(raw) for raw, _client in self._queue]
        return RESUME_PREFIX + json.dumps(
            {
                "running": turn is not None,
                "user_message_id": turn.user_message_id if turn is not None else None,
                "last_message_id": self.last_message_id,
                "queued": [
                    {"id": frame.message_id, "text": frame.text}
                    | ({"attachments": len(frame.attachments)} if frame.attachments else {})
                    for frame in queued
                    if frame.message_id
                ],
                "error": error,
            }
        )

    def _is_settled_approval(self, frame: str) -> bool:
        """Whether ``frame`` asks for an approval that no longer waits."""
        if not frame.startswith(TOOL_APPROVAL_PREFIX) or self._broker is None:
            return False
        return json.loads(frame[len(TOOL_APPROVAL_PREFIX) :])["call_id"] not in self._broker.waiting

    def _detach(self, client: ChatClient) -> None:
        if client in self._clients:
            self._clients.remove(client)
        if client is self._speaker:
            self._speaker = None
        if not any(other.has_page for other in self._clients):
            for broker in self._page_brokers:
                broker.close()
        self._wake.set()

    async def _read(self, client: ChatClient) -> None:
        try:
            while True:
                raw = await client.transport.receive_text()
                if self._consume(raw):
                    continue
                if len(self._queue) >= MAX_QUEUED_MESSAGES:
                    await self._overflow(client)
                    return
                self._queue.append((raw, client))
                self.idle.clear()
                self._wake.set()
        except WebSocketDisconnect as error:
            if error.code == status.WS_1012_SERVICE_RESTART:
                self._refuse_waiting()
        except RuntimeError as error:
            # Starlette's answer to a read after the socket was already closed
            # (for example by a failed send): the normal end of the connection.
            logger.info("Chat socket closed: %s", error)
        except Exception as error:  # noqa: BLE001 - any read failure ends the connection
            logger.warning("Chat socket read failed: %s", error)
        finally:
            self._detach(client)

    def _consume(self, raw: str) -> bool:
        handlers = (self._broker, *self._page_brokers, self._control)
        return any(handler.handle_frame(raw) for handler in handlers if handler is not None)

    async def _overflow(self, client: ChatClient) -> None:
        logger.warning("Ending chat session: more than %d messages queued during one turn", MAX_QUEUED_MESSAGES)
        self.ended = True
        self._queue.clear()
        self._refuse_waiting()
        with contextlib.suppress(Exception):
            await client.transport.close(code=status.WS_1008_POLICY_VIOLATION)

    # -- messages ------------------------------------------------------------

    async def receive(self) -> str:
        """Return the next user message frame; raise ``WebSocketDisconnect`` once nobody watches and none waits."""
        while True:
            if self._queue:
                raw, self._speaker = self._queue.popleft()
                return raw
            if self.ended or not self.watched:
                self.ended = True
                raise WebSocketDisconnect()
            self._wake.clear()
            await self._wake.wait()

    async def send(self, text: str) -> None:
        """Send a frame to every client and keep it for one that attaches during the turn."""
        if text.startswith(_PAGE_REQUEST_PREFIXES):
            await self._send_to_page(text)
            return
        if self._turn is not None:
            self._turn.frames.append(text)
        for client in list(self._clients):
            if client.takes(text):
                await self._send_to(client, text)

    async def _send_to_page(self, text: str) -> None:
        pages = [client for client in self._clients if client.has_page]
        if pages:
            await self._send_to(self._speaker if self._speaker in pages else pages[-1], text)

    async def _send_to(self, client: ChatClient, text: str) -> None:
        try:
            await client.transport.send_text(text)
        except Exception as error:  # noqa: BLE001 - a gone client must not abort the turn
            logger.info("Chat socket send failed, treating the client as gone: %s", error)
            self._detach(client)
