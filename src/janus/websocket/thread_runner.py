"""Runs replies in conversations no browser has open: threads started from the main chat.

:class:`ThreadSocket` stands in for a browser's WebSocket just long enough to hand one frame to
:func:`~janus.websocket.chat.ws_chat`, then leaves; the session works on by itself and a browser that opens the
conversation joins it (``websocket/chat_inbox.py``). At most :data:`MAX_RUNNING` per user work at once, the others
wait in order. What waits lives in this process: after a restart such a thread shows as interrupted and the user
continues it.
"""

from __future__ import annotations

import asyncio
import contextvars
import json
import logging
import threading
from collections import deque
from collections.abc import Coroutine
from typing import Any

from fastapi import WebSocketDisconnect, status
from starlette.websockets import WebSocketState

from janus import database, models
from janus.services import chat_threads, live_chats
from janus.websocket.chat import ws_chat
from janus.websocket.chat_inbox import ChatInbox

logger = logging.getLogger("janus")

#: Replies per user that run at once without a browser.
MAX_RUNNING = 4


class ThreadSocket:
    """A chat client that says one thing and leaves."""

    def __init__(self, frame: str) -> None:
        """Hand ``frame`` to the session."""
        self.client_state = self.application_state = WebSocketState.CONNECTED
        self._frame: str | None = frame
        #: Set once the session has queued the frame.
        self.delivered = asyncio.Event()

    async def accept(self) -> None:
        """Nothing to negotiate."""

    async def close(self, code: int = status.WS_1000_NORMAL_CLOSURE) -> None:
        """The session ended."""
        self.client_state = self.application_state = WebSocketState.DISCONNECTED

    async def receive_text(self) -> str:
        """The frame, then the end of the connection."""
        if self._frame is not None:
            frame, self._frame = self._frame, None
            return frame
        self.delivered.set()
        raise WebSocketDisconnect(status.WS_1000_NORMAL_CLOSURE)

    async def send_text(self, frame: str) -> None:
        """Nobody reads along; the reply is stored."""


class ThreadRunner:
    """The queue and the running replies of every user; implements :class:`chat_threads.ThreadRunner`."""

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        """Run everything on ``loop``, the app's event loop."""
        self._loop = loop
        self._lock = threading.Lock()
        self._waiting: dict[int, deque[int]] = {}
        #: Conversations that hold a slot, whether their reply has begun yet or not.
        self._running: dict[int, set[int]] = {}
        #: Conversations that get another look once their slot is free.
        self._again: set[tuple[int, int]] = set()
        self._tasks: set[asyncio.Task[None]] = set()

    def start(self, user_id: int, conversation_id: int, *, again: bool = False) -> None:
        """Answer what still has no reply in the conversation; ``again``: also what comes up during its reply."""
        with self._lock:
            queue = self._waiting.setdefault(user_id, deque())
            if conversation_id in queue:
                return
            if conversation_id in self._running.get(user_id, set()):
                if again:
                    self._again.add((user_id, conversation_id))
                return
            queue.append(conversation_id)
        live_chats.announce(user_id)
        # In an empty context: with the tool call's own, the agent stream of the main chat would take the thread's
        # replies and tool calls for its own and show them in the main chat's reply.
        self._loop.call_soon_threadsafe(self._fill, user_id, context=contextvars.Context())

    def waiting(self, user_id: int) -> frozenset[int]:
        """The user's conversations that wait for a slot or hold one."""
        with self._lock:
            return frozenset({*self._waiting.get(user_id, ()), *self._running.get(user_id, ())})

    def forget(self, user_id: int, conversation_id: int) -> None:
        """Drop what waits for a conversation that is being deleted."""
        with self._lock:
            self._again.discard((user_id, conversation_id))
            queue = self._waiting.get(user_id)
            if queue is not None:
                self._waiting[user_id] = deque(item for item in queue if item != conversation_id)

    def _fill(self, user_id: int) -> None:
        """Give free slots to what waits, in order."""
        while True:
            with self._lock:
                queue = self._waiting.get(user_id)
                running = self._running.setdefault(user_id, set())
                if not queue or len(running) >= MAX_RUNNING:
                    if not queue:
                        self._waiting.pop(user_id, None)
                    if not running:
                        del self._running[user_id]
                    return
                conversation_id = queue.popleft()
                running.add(conversation_id)
            self._keep(self._run(user_id, conversation_id))

    def _keep(self, work: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        task = self._loop.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def _run(self, user_id: int, conversation_id: int) -> None:
        """Hold one slot until the conversation has nothing left to answer."""
        socket = ThreadSocket(json.dumps({"type": "continue"}))
        serving = self._keep(self._serve(socket, user_id, conversation_id))
        delivered = self._loop.create_task(socket.delivered.wait())
        try:
            await asyncio.wait({serving, delivered}, return_when=asyncio.FIRST_COMPLETED)
            session = live_chats.get(user_id, conversation_id)
            if socket.delivered.is_set() and isinstance(session, ChatInbox):
                await session.idle.wait()  # a browser may keep the session itself open much longer
        finally:
            delivered.cancel()
            with self._lock:
                self._running[user_id].discard(conversation_id)
                if (user_id, conversation_id) in self._again:
                    self._again.discard((user_id, conversation_id))
                    self._waiting.setdefault(user_id, deque()).append(conversation_id)
            live_chats.announce(user_id)
            self._fill(user_id)

    async def _serve(self, socket: ThreadSocket, user_id: int, conversation_id: int) -> None:
        with database.SessionLocal() as db:
            user = db.get(models.User, user_id)
            if user is None:
                return
            db.expunge(user)
        try:
            # `page_ui`: UI blocks are stored with the reply; page actions answer "disconnected" without a page.
            await ws_chat(
                socket, conversation_id=conversation_id, tool_events=True, page_ui=True, resume=False, user=user
            )
        except Exception:  # nobody awaits this; ws_chat reports its own failures
            logger.exception("Thread %s of user %s failed", conversation_id, user_id)


def bind_to_running_loop() -> None:
    """Run threads on the app's event loop (called at startup)."""
    chat_threads.runner = ThreadRunner(asyncio.get_running_loop())
