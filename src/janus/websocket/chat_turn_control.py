"""Stop and redirect a running chat turn (``/ws/chat``).

One :class:`TurnControl` belongs to one chat session. The session's
reader (``websocket/chat_inbox.py``) hands it two client frames:

* ``{"type": "stop"}`` asks to stop the running turn. Waiting approval
  requests are refused at once (the ``on_stop`` listeners), tools that have
  not started yet are refused (``BLOCKED: ... the user stopped this reply``),
  and :func:`stoppable` ends the reply stream as soon as no tool is running:
  none inside :meth:`TurnControl.guard` and none whose ``__TOOL_EVENT__``
  start has no end yet (a call waiting for approval ends at once, refused). A
  tool that already runs on a worker thread cannot be interrupted: the stop
  waits for it, so no tool thread is still using the turn's database session
  when the turn is stored, and every started call is stored with its end.
* ``{"type": "steer", "id", "text"}`` adds a message to the running turn.
  :meth:`TurnControl.format_scratchpad` (the agent's ``message_formatter``)
  places it in the agent's scratchpad at its next step, after the tool
  results it already has, so the model reads it before it decides what to do
  next. A steer the turn did not reach (the model was already writing its
  final answer, or the turn was stopped) is returned by
  :meth:`TurnControl.end_turn` and runs as the next message. Outside a turn a
  steer frame is not consumed, so the reader queues it as a normal message.

Every steer is announced with ``__STEERED__:{"id", "mode", "text"}``: ``inline``
when the running turn read it, ``next`` when it runs as the following message.
A steer is the user's own text, never page content, so it is not scanned.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import threading
from collections import deque
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass
from typing import Any

from langchain_classic.agents.format_scratchpad.tools import format_to_tool_messages
from langchain_core.messages import BaseMessage, HumanMessage
from langchain_core.tools import BaseTool, StructuredTool

from janus.runtime_adapter import ToolCallLog, ToolCallRecord
from janus.services import tool_call_events

STOP_FRAME_TYPE = "stop"
STEER_FRAME_TYPE = "steer"
#: Sent once a stop took effect, before the stopped reply's ``__END__``.
STOPPED_FRAME = "__STOPPED__"
#: Ends a stopped reply, live and as stored, so a reload and the model both see it.
STOPPED_NOTE = "\n\n_Stopped._"
#: The question under a reply that paused at its step limit; its one answer goes on, *Skip* leaves it.
PAUSED_QUESTION = "Shall I go on?"
PAUSED_ANSWER = "Continue"
STEERED_PREFIX = "__STEERED__:"
STEER_INLINE = "inline"
STEER_NEXT = "next"
#: Call-log detail of a tool refused because the user stopped the reply.
STOPPED_REASON = "user_stopped"
#: Steers one turn holds before further ones queue as normal messages.
MAX_PENDING_STEERS = 8
MAX_STEER_ID_CHARS = 64
#: How often :meth:`TurnControl.wait_until_stoppable` re-checks the running tools.
_IDLE_POLL_SECONDS = 0.2


@dataclass(frozen=True)
class SteerMessage:
    """A message the user added to the running turn; ``id`` is the client's."""

    id: str
    text: str


def steer_marker(steer_id: str, mode: str, text: str) -> str:
    """Return the ``__STEERED__`` frame announcing where steer ``steer_id`` went.

    ``text`` is for a client that did not send it itself (another tab, or after a reload).
    """
    return STEERED_PREFIX + json.dumps({"id": steer_id, "mode": mode, "text": text})


def steer_prompt(text: str) -> str:
    """Return the model's copy of a steer: the user's text, marked as added mid-reply."""
    return f"(The user added this while you were working on your reply.)\n{text}"


def stopped_tool_reply(tool_name: str) -> str:
    """Return the refusal a tool answers once the reply was stopped (phase ``blocked``)."""
    return f"BLOCKED: {tool_name} was not run because the user stopped this reply."


def parse_steer(payload: dict[str, Any]) -> SteerMessage | None:
    """Return the steer of a ``steer`` frame's payload, or ``None`` when it has no text."""
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        return None
    raw_id = payload.get("id")
    steer_id = raw_id[:MAX_STEER_ID_CHARS] if isinstance(raw_id, str) else ""
    return SteerMessage(id=steer_id, text=text.strip())


class TurnControl:
    """Stop and steer state of one chat connection; construct it inside the connection's event loop."""

    def __init__(self) -> None:
        """Bind to the running loop; no turn is active until :meth:`begin_turn`."""
        self._loop = asyncio.get_running_loop()
        self._lock = threading.Lock()
        self._active = False
        self._stopping = False
        self._stop_event = asyncio.Event()
        self._running_tools = 0
        #: Calls whose streamed start event has no terminal event yet (event loop only).
        self._open_calls: set[str] = set()
        self._tools_changed = asyncio.Event()
        self._pending: list[SteerMessage] = []
        self._placed: list[tuple[int, SteerMessage]] = []
        self._unannounced: list[SteerMessage] = []
        #: What :meth:`remind` placed, by its position in the scratchpad like ``_placed``.
        self._reminder: Callable[[Sequence[Any]], str | None] | None = None
        self._reminded: tuple[int, str] | None = None
        self._on_stop: list[Callable[[], None]] = []
        #: Steers a turn did not reach, as message frames; they run before anything else is read (event loop only).
        self.carried_over: deque[str] = deque()
        #: Whether the last turn ended because the user stopped it.
        self.stopped = False

    # -- turn lifecycle (event loop) --------------------------------------

    def on_stop(self, listener: Callable[[], None]) -> None:
        """Call ``listener`` on the event loop when a stop is requested (e.g. refuse waiting approvals)."""
        self._on_stop.append(listener)

    def begin_turn(self) -> None:
        """Start a turn: no stop requested, no steer pending."""
        with self._lock:
            self._active = True
            self._stopping = False
            self._pending.clear()
            self._placed.clear()
            self._unannounced.clear()
            self._reminder = None
            self._reminded = None
        self._open_calls.clear()
        self._stop_event.clear()
        self.stopped = False

    def end_turn(self) -> list[SteerMessage]:
        """End the turn and return the steers it never read, oldest first, to run as next messages."""
        with self._lock:
            self._active = False
            leftover = list(self._pending)
            self._pending.clear()
        return leftover

    def drop_waiting(self) -> None:
        """Forget the messages no turn has read yet (event loop)."""
        with self._lock:
            self._pending.clear()
        self.carried_over.clear()

    def placed_steers(self) -> list[SteerMessage]:
        """Return the steers the running (or last) turn read, in order."""
        with self._lock:
            return [steer for _, steer in self._placed]

    def drain_announcements(self) -> list[SteerMessage]:
        """Return the steers read since the last call, so each is stored and announced once."""
        with self._lock:
            drained = list(self._unannounced)
            self._unannounced.clear()
        return drained

    @property
    def stop_requested(self) -> bool:
        """Whether the running turn was asked to stop."""
        return self._stop_event.is_set()

    def request_stop(self) -> None:
        """Stop the running turn: refuse new tool calls and notify the ``on_stop`` listeners."""
        with self._lock:
            if not self._active or self._stopping:
                return
            self._stopping = True
        self._stop_event.set()
        for listener in self._on_stop:
            listener()

    def ready_to_stop(self) -> bool:
        """Whether a stop was requested and no tool of the turn is running any more."""
        with self._lock:
            return self._stop_event.is_set() and self._running_tools == 0 and not self._open_calls

    async def wait_until_stoppable(self) -> None:
        """Return once a stop was requested and no tool of the turn is running any more."""
        await self._stop_event.wait()
        while True:
            if self.ready_to_stop():
                return
            self._tools_changed.clear()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._tools_changed.wait(), _IDLE_POLL_SECONDS)

    def observe(self, token: str) -> None:
        """Track the calls a streamed ``__TOOL_EVENT__`` frame opens or closes."""
        event = tool_call_events.parse_marker(token)
        if event is None:
            return
        if event.phase == tool_call_events.PHASE_START:
            self._open_calls.add(event.call_id)
        else:
            self._open_calls.discard(event.call_id)
        self._tools_changed.set()

    # -- client frames (event loop) ----------------------------------------

    def handle_frame(self, raw: str) -> bool:
        """Consume a ``stop`` frame, or a ``steer`` frame while a turn runs; return whether ``raw`` was consumed."""
        try:
            payload = json.loads(raw)
        except (TypeError, ValueError):
            return False
        if not isinstance(payload, dict):
            return False
        frame_type = payload.get("type")
        if frame_type == STOP_FRAME_TYPE:
            self.request_stop()  # a stop between turns has nothing to stop
            return True
        if frame_type != STEER_FRAME_TYPE:
            return False
        steer = parse_steer(payload)
        if steer is None:
            return True  # nothing to add
        with self._lock:
            if not self._active or len(self._pending) >= MAX_PENDING_STEERS:
                return False  # queued as a normal message
            self._pending.append(steer)
        return True

    def remind(self, reminder: Callable[[Sequence[Any]], str | None]) -> None:
        """Let ``reminder`` look at this turn's steps before each new one; its first text is told to the model once.

        Janus's own words: neither stored, nor announced, nor taken for the user's.
        """
        with self._lock:
            self._reminder = reminder

    # -- worker-thread side --------------------------------------------------

    def format_scratchpad(self, steps: Sequence[Any]) -> list[BaseMessage]:
        """Format the agent's scratchpad with each steer after the steps that came before it.

        LangChain calls this once per agent step (on a worker thread). Pending
        steers are placed after all steps so far; a placed steer keeps its
        position, so the transcript the model sees only ever grows.
        """
        with self._lock:
            if self._active and not self._stopping and self._pending:
                for steer in self._pending:
                    self._placed.append((len(steps), steer))
                    self._unannounced.append(steer)
                self._pending.clear()
            if self._reminder is not None and self._reminded is None and (text := self._reminder(steps)):
                self._reminded = (len(steps), text)
            placed = [(position, steer_prompt(steer.text)) for position, steer in self._placed]
            if self._reminded is not None:
                placed.append(self._reminded)
                placed.sort(key=lambda item: item[0])
        messages: list[BaseMessage] = []
        start = 0
        for position, text in placed:
            end = min(position, len(steps))
            messages.extend(format_to_tool_messages(list(steps[start:end])))
            messages.append(HumanMessage(content=text))
            start = max(start, end)
        messages.extend(format_to_tool_messages(list(steps[start:])))
        return messages

    def guard(self, tool: BaseTool, tool_id: str, log: ToolCallLog) -> BaseTool:
        """Return ``tool`` wrapped so it is refused once the reply was stopped and counted while it runs."""

        def run(**kwargs):
            with self._lock:
                refused = self._stopping
                if not refused:
                    self._running_tools += 1
            if refused:
                log.records.append(ToolCallRecord(tool.name, tool_id, "refused", STOPPED_REASON))
                return stopped_tool_reply(tool.name)
            try:
                return tool.invoke(kwargs)
            finally:
                with self._lock:
                    self._running_tools -= 1
                with contextlib.suppress(RuntimeError):  # the connection's loop is gone
                    self._loop.call_soon_threadsafe(self._tools_changed.set)

        return StructuredTool.from_function(
            func=run,
            name=tool.name,
            description=tool.description,
            args_schema=tool.args_schema,
            infer_schema=False,
        )


async def stoppable(stream: AsyncIterator[str], control: TurnControl) -> AsyncIterator[str]:
    """Yield ``stream`` until it ends, or until ``control`` was stopped and no tool runs any more.

    On a stop the pending read is cancelled, which ends the model call, and
    ``control.stopped`` is set. A stop also wins a race with the stream: once
    it may stop, no further text is yielded (protocol frames still are, so
    open calls close), and a stream that ends after a stop counts as stopped.
    """
    iterator = stream.__aiter__()
    stop_ready = asyncio.ensure_future(control.wait_until_stoppable())
    try:
        while True:
            next_item = asyncio.ensure_future(iterator.__anext__())
            await asyncio.wait({next_item, stop_ready}, return_when=asyncio.FIRST_COMPLETED)
            if next_item.done():
                try:
                    token = next_item.result()
                except StopAsyncIteration:
                    control.stopped = control.stop_requested
                    return
                control.observe(token)
                if not token.startswith("__") and control.ready_to_stop():
                    control.stopped = True
                    return
                yield token
                continue
            next_item.cancel()
            with contextlib.suppress(BaseException):
                await next_item
            control.stopped = True
            return
    finally:
        stop_ready.cancel()
        with contextlib.suppress(BaseException):
            await stop_ready
        aclose = getattr(iterator, "aclose", None)
        if aclose is not None:
            with contextlib.suppress(BaseException):
                await aclose()


__all__ = [
    "MAX_PENDING_STEERS",
    "STEERED_PREFIX",
    "STEER_FRAME_TYPE",
    "STEER_INLINE",
    "PAUSED_ANSWER",
    "PAUSED_QUESTION",
    "STEER_NEXT",
    "STOPPED_FRAME",
    "STOPPED_NOTE",
    "STOPPED_REASON",
    "STOP_FRAME_TYPE",
    "SteerMessage",
    "TurnControl",
    "parse_steer",
    "steer_marker",
    "steer_prompt",
    "stoppable",
    "stopped_tool_reply",
]
