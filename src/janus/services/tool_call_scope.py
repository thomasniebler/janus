"""Which chat tool call is running: the id its tool events carry, for code deep inside the tool.

The chat sets it around each call (``AgentLoop``, and the run of a call approved later); a run without the user sets
none. ``tool_undo`` reads it to tie what a tool changed to the tool line that can take it back. A leaf module, so
the agent loop can import it.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from contextvars import ContextVar

_CALL: ContextVar[str | None] = ContextVar("janus_tool_call_id", default=None)


@contextlib.contextmanager
def during_call(call_id: str | None) -> Iterator[None]:
    """Name the chat tool call that runs inside this block."""
    token = _CALL.set(call_id)
    try:
        yield
    finally:
        _CALL.reset(token)


def current() -> str | None:
    """The id of the chat tool call that is running, or ``None`` outside one."""
    return _CALL.get()
