"""The conversation history a chat turn sends to the model, read from the stored conversation.

Each turn keeps its reply's tool calls (``conversation_tool_calls``) so the
model still has what a tool read earlier, such as a mail it is asked to
answer, after the user corrects a draft. :func:`load_history` rebuilds the
turns of a stored conversation; :func:`stored_tool_calls` turns one reply's
rows into :class:`~janus.services.llm_messages.HistoryToolCall`, both when
loading and right after a turn is stored. ``services/llm_messages.py`` decides
how much of it the model gets.

Rows from before ``model_args``/``model_output`` existed fall back to the
display copies (``args``, ``result_preview``). A result that carried the
suspected-injection warning is never replayed (:data:`WITHHELD_RESULT`).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from janus import models, prompt_injection
from janus.services import tool_call_events
from janus.services.llm_messages import WITHHELD_RESULT, HistoryToolCall, HistoryTurn


def _args(row: models.ConversationToolCall) -> dict[str, Any]:
    if isinstance(row.model_args, dict):
        return row.model_args
    if isinstance(row.args, dict):
        return row.args
    if isinstance(row.args, str):  # a display copy too large to keep as an object
        return {"truncated_arguments": row.args}
    return {}


def _output(row: models.ConversationToolCall) -> str | None:
    if row.phase == tool_call_events.PHASE_START:
        return None  # the call never finished
    if row.model_output is not None:
        output = row.model_output
    elif row.result_preview is not None:
        output = row.result_preview
        if row.result_truncated:
            output = prompt_injection.close_open_boundary(output)
    else:
        return None
    return WITHHELD_RESULT if prompt_injection.is_suspected_output(output) else output


def stored_tool_calls(rows: Iterable[models.ConversationToolCall]) -> tuple[HistoryToolCall, ...]:
    """Return one reply's stored tool calls, in call order, as the model made and read them."""
    ordered = sorted(rows, key=lambda row: row.position)
    return tuple(HistoryToolCall(name=row.tool_name, args=_args(row), output=_output(row)) for row in ordered)


def load_history(stored_messages: Sequence[models.ConversationMessage]) -> list[HistoryTurn]:
    """Return the turns of a stored conversation, oldest first.

    A message added to a running reply (a steer) is stored as a second user
    message and joins the one before it. A conversation's first message may be
    Janus's own opening (JAN-319): it is kept with an empty user text. An
    assistant message without a user message before it is skipped otherwise,
    and a last user message without a reply is kept with an empty reply.
    """
    history: list[HistoryTurn] = []
    pending_user: str | None = None
    for msg in stored_messages:
        if msg.role == models.MessageRole.USER:
            pending_user = msg.content if pending_user is None else f"{pending_user}\n\n{msg.content}"
        elif msg.role == models.MessageRole.ASSISTANT and (pending_user is not None or not history):
            history.append(HistoryTurn(pending_user or "", msg.content, stored_tool_calls(msg.tool_calls)))
            pending_user = None
    if pending_user is not None:
        history.append(HistoryTurn(pending_user, ""))
    return history


__all__ = ["load_history", "stored_tool_calls"]
