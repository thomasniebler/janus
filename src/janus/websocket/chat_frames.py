"""The events of a chat session and their one wire form.

A session tells its clients what happens as events: a piece of the reply, a tool call, an approval request,
the end of the turn. On the wire each is one text frame, most of them a ``__NAME__:`` prefix and a body. This
module is the only place that turns one into the other: the session and the inbox build events with the
functions here, and a client that is not a browser (the linked Telegram chat) reads them with :func:`parse`
instead of looking at prefixes itself.

The prefixes of what tools and brokers send stay defined with their services; this module knows them all.
"""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from janus.services import plan_step_events, tool_call_events
from janus.services.tool_approval import TOOL_APPROVAL_PREFIX
from janus.services.ui_actions import UI_ACTION_PREFIX
from janus.services.ui_blocks import UI_BLOCK_PREFIX
from janus.services.ui_introspection import UI_INTROSPECTION_PREFIX
from janus.websocket.chat_turn_control import STEERED_PREFIX, STOPPED_FRAME


class Kind(StrEnum):
    """What a frame says."""

    TEXT = "text"
    CONVERSATION = "conversation"
    TOOL_SELECTION = "tool_selection"
    START = "start"
    END = "end"
    STOPPED = "stopped"
    ERROR = "error"
    RESUME = "resume"
    USER_MESSAGE = "user_message"
    STEERED = "steered"
    TOOL_EVENT = "tool_event"
    TOOL_HISTORY = "tool_history"
    LEGACY_TOOL_MARKER = "legacy_tool_marker"
    PLAN_EVENT = "plan_event"
    TOOL_APPROVAL = "tool_approval"
    UI_ACTION = "ui_action"
    UI_BLOCK = "ui_block"
    UI_INTROSPECT = "ui_introspect"


RESUME_PREFIX = "__RESUME__:"
USER_MESSAGE_PREFIX = "__USER_MESSAGE__:"

#: Frames that are one fixed word.
_WORDS = {Kind.START: "__START__", Kind.END: "__END__", Kind.STOPPED: STOPPED_FRAME}
#: Frames that are a prefix and a body.
_PREFIXES = {
    Kind.CONVERSATION: "__CONVERSATION_ID__:",
    Kind.TOOL_SELECTION: "__TOOL_SELECTION__:",
    Kind.ERROR: "__ERROR__:",
    Kind.RESUME: RESUME_PREFIX,
    Kind.USER_MESSAGE: USER_MESSAGE_PREFIX,
    Kind.STEERED: STEERED_PREFIX,
    Kind.TOOL_EVENT: tool_call_events.TOOL_EVENT_PREFIX,
    Kind.TOOL_HISTORY: tool_call_events.TOOL_HISTORY_PREFIX,
    Kind.PLAN_EVENT: plan_step_events.PLAN_EVENT_PREFIX,
    Kind.TOOL_APPROVAL: TOOL_APPROVAL_PREFIX,
    Kind.UI_ACTION: UI_ACTION_PREFIX,
    Kind.UI_BLOCK: UI_BLOCK_PREFIX,
    Kind.UI_INTROSPECT: UI_INTROSPECTION_PREFIX,
}
_KIND_OF_WORD = {word: kind for kind, word in _WORDS.items()}

#: Only a client that opted in to tool events understands these.
TOOL_EVENT_KINDS = frozenset({Kind.TOOL_EVENT, Kind.PLAN_EVENT, Kind.TOOL_APPROVAL})
#: Requests that only an attached web page can answer.
PAGE_REQUEST_KINDS = frozenset({Kind.UI_ACTION, Kind.UI_INTROSPECT})


@dataclass(frozen=True)
class ChatEvent:
    """One thing a session tells its clients."""

    kind: Kind
    #: The frame without its prefix: reply text, an id, or JSON.
    body: str = ""
    #: A legacy tool marker's own prefix, kept so the frame goes out as it came.
    prefix: str = ""

    @property
    def frame(self) -> str:
        """The wire form."""
        if self.kind in _WORDS:
            return _WORDS[self.kind]
        return (self.prefix or _PREFIXES.get(self.kind, "")) + self.body

    @property
    def data(self) -> Any:
        """The body of a JSON frame."""
        return json.loads(self.body)

    @property
    def message(self) -> str:
        """An error's text as the user reads it."""
        return html.unescape(self.body)

    @property
    def is_reply_text(self) -> bool:
        """Whether this is a piece of what Janus says."""
        return self.kind is Kind.TEXT


def parse(frame: str) -> ChatEvent:
    """Read one frame; whatever is no known frame is reply text."""
    if frame in _KIND_OF_WORD:
        return ChatEvent(_KIND_OF_WORD[frame])
    for kind, prefix in _PREFIXES.items():
        if frame.startswith(prefix):
            return ChatEvent(kind, frame[len(prefix) :])
    for prefix in tool_call_events.LEGACY_TOOL_MARKER_PREFIXES:
        if frame.startswith(prefix):
            return ChatEvent(Kind.LEGACY_TOOL_MARKER, frame[len(prefix) :], prefix)
    return ChatEvent(Kind.TEXT, frame)


def conversation(conversation_id: int) -> ChatEvent:
    """The conversation this session is about."""
    return ChatEvent(Kind.CONVERSATION, str(conversation_id))


def tool_selection(payload: dict[str, Any]) -> ChatEvent:
    """The tools this turn may use."""
    return ChatEvent(Kind.TOOL_SELECTION, json.dumps(payload))


def start() -> ChatEvent:
    """The reply begins."""
    return ChatEvent(Kind.START)


def end() -> ChatEvent:
    """The reply is stored; the turn is over."""
    return ChatEvent(Kind.END)


def stopped() -> ChatEvent:
    """The user stopped the reply."""
    return ChatEvent(Kind.STOPPED)


def error(message: str) -> ChatEvent:
    """The session ends with ``message``."""
    return ChatEvent(Kind.ERROR, html.escape(message))


def resume(state: dict[str, Any]) -> ChatEvent:
    """Where the conversation stands, for a client that just came."""
    return ChatEvent(Kind.RESUME, json.dumps(state))


def user_message(said: dict[str, Any]) -> ChatEvent:
    """A message another client sent."""
    return ChatEvent(Kind.USER_MESSAGE, json.dumps(said))
