"""The conversation history a chat turn sends to the model, read from the stored conversation.

Each turn keeps its reply's tool calls (``conversation_tool_calls``) so the
model still has what a tool read earlier, such as a mail it is asked to
answer, after the user corrects a draft. :func:`load_history` rebuilds the
turns of a stored conversation; :func:`stored_tool_calls` turns one reply's
rows into :class:`~janus.services.llm_messages.HistoryToolCall`, both when
loading and right after a turn is stored. ``services/llm_messages.py`` decides
how much of it the model gets; :func:`replayed_untrusted_reads` names the
untrusted results among it for the turn trace.

Rows from before ``model_args``/``model_output`` existed fall back to the
display copies (``args``, ``result_preview``). A result that carried the
suspected-injection warning is never replayed (:data:`WITHHELD_RESULT`).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import replace
from typing import Any

from janus import models, prompt_injection
from janus.services import chat_attachments, tool_call_events
from janus.services.llm_messages import (
    WITHHELD_RESULT,
    HistoryToolCall,
    HistoryTurn,
    MessageAttachment,
    replay_plan,
)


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
    return tuple(
        HistoryToolCall(name=row.tool_name, args=_args(row), output=_output(row), tool_id=row.tool_id)
        for row in ordered
    )


def load_history(stored_messages: Sequence[models.ConversationMessage]) -> list[HistoryTurn]:
    """Return the turns of a stored conversation, oldest first.

    A message added to a running reply (a steer) is stored as a second user
    message and joins the one before it. A conversation's first message may be
    Janus's own opening (JAN-319): it is kept with an empty user text. Any other
    assistant message without a user message before it goes on with the reply
    before it, and a last user message without a reply is kept with an empty reply.
    """
    history: list[HistoryTurn] = []
    pending_user: str | None = None
    files: tuple[MessageAttachment, ...] = ()
    for msg in stored_messages:
        if msg.role == models.MessageRole.USER:
            pending_user = msg.content if pending_user is None else f"{pending_user}\n\n{msg.content}"
            files += chat_attachments.for_model(msg.attachments)
        elif msg.role == models.MessageRole.ASSISTANT and (pending_user is not None or not history):
            history.append(HistoryTurn(pending_user or "", msg.content, stored_tool_calls(msg.tool_calls), files))
            pending_user, files = None, ()
        elif msg.role == models.MessageRole.ASSISTANT:
            last = history[-1]  # Janus went on by itself: the user answered an approval request
            history[-1] = replace(
                last,
                assistant="\n\n".join(filter(None, [last.assistant, msg.content])),
                tool_calls=(*last.tool_calls, *stored_tool_calls(msg.tool_calls)),
            )
    if pending_user is not None:
        history.append(HistoryTurn(pending_user, "", attachments=files))
    return history


def replayed_untrusted_reads(history: Sequence[HistoryTurn]) -> list[HistoryToolCall]:
    """Return the earlier calls whose untrusted result this turn's model call gets again, in full.

    The chat turn records them in its trace like reads of this turn, so a
    draft automation made from, say, a mail read earlier is still labelled as
    made after untrusted content (JAN-235). They carry no injection rules: a
    flagged result is never replayed.
    """
    plan = replay_plan(history)
    return [
        call
        for turn_index, turn in enumerate(history)
        for position, call in enumerate(turn.tool_calls)
        if (turn_index, position) in plan.full
        and call.output is not None
        and prompt_injection.is_spotlighted(call.output)
    ]


__all__ = ["load_history", "replayed_untrusted_reads", "stored_tool_calls"]
