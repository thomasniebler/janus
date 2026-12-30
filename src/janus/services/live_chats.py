"""Which chats are working right now, shared by the chat socket and the conversations API.

A chat session (``websocket/chat_inbox.py``) registers under its owner and conversation as long
as it lives, whether or not a browser watches it. In-process, like ``domain_changes``: Janus runs
as one backend process.
"""

from __future__ import annotations

import threading
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

from janus import domain_changes

#: What a chat is doing: writing a reply, or waiting for the user's Approve / Deny.
Activity = Literal["running", "approval"]


@dataclass(frozen=True)
class WaitingApproval:
    """One tool call that waits for the user's Approve / Deny."""

    call_id: str
    #: The tool as the approval card names it.
    tool: str
    since: datetime


class LiveChat(Protocol):
    """A chat session as other code sees it."""

    @property
    def activity(self) -> Activity | None:
        """What the session is doing, or ``None`` between turns."""
        ...

    @property
    def waiting_approvals(self) -> list[WaitingApproval]:
        """The calls that wait for the user; safe from any thread."""
        ...

    def request_stop(self, *, drop_waiting: bool = False) -> None:
        """Stop the running reply, and with ``drop_waiting`` answer nothing that waits; safe from any thread."""
        ...

    def post(self, text: str, attachments: Sequence[str] = ()) -> bool:
        """Take a message of the user from outside a socket; ``False`` when the session has ended.

        It joins the running reply, or runs next (always with ``attachments``, ids of the user's uploaded files).
        For worker threads only: it waits for the session's event loop.
        """
        ...


_lock = threading.Lock()
_sessions: dict[tuple[int, int], LiveChat] = {}
#: Why a reply nobody watched failed, told to the user when they open that chat again.
_errors: dict[tuple[int, int], str] = {}


def register(user_id: int, conversation_id: int, session: LiveChat) -> None:
    """Make ``session`` the live session of the conversation."""
    with _lock:
        _sessions[(user_id, conversation_id)] = session


def unregister(user_id: int, conversation_id: int, session: LiveChat) -> None:
    """Forget ``session``, unless another one took its place."""
    with _lock:
        if _sessions.get((user_id, conversation_id)) is session:
            del _sessions[(user_id, conversation_id)]


def get(user_id: int, conversation_id: int) -> LiveChat | None:
    """The owner's live session of the conversation, if any."""
    with _lock:
        return _sessions.get((user_id, conversation_id))


def activities(user_id: int) -> dict[int, Activity]:
    """What each of the user's working chats is doing, by conversation id."""
    with _lock:
        sessions = [(key[1], session) for key, session in _sessions.items() if key[0] == user_id]
    return {conversation_id: activity for conversation_id, session in sessions if (activity := session.activity)}


def waiting_approvals(user_id: int) -> list[tuple[int, WaitingApproval]]:
    """Every tool call that waits for the user, with the id of its conversation."""
    with _lock:
        sessions = [(key[1], session) for key, session in _sessions.items() if key[0] == user_id]
    return [
        (conversation_id, approval) for conversation_id, session in sessions for approval in session.waiting_approvals
    ]


def stop(user_id: int, conversation_id: int, *, drop_waiting: bool = False) -> None:
    """Stop the conversation's running reply, if any; ``drop_waiting`` also drops the messages that wait there."""
    session = get(user_id, conversation_id)
    if session is not None:
        session.request_stop(drop_waiting=drop_waiting)


def announce(user_id: int) -> None:
    """Tell the user's open browsers to reload the conversation list."""
    domain_changes.bus.publish({user_id: {domain_changes.CONVERSATIONS}})


def keep_error(user_id: int, conversation_id: int, message: str) -> None:
    """Keep the failure of a reply nobody watched."""
    with _lock:
        _errors[(user_id, conversation_id)] = message


def take_error(user_id: int, conversation_id: int) -> str | None:
    """Return (once) the failure kept for the conversation."""
    with _lock:
        return _errors.pop((user_id, conversation_id), None)
