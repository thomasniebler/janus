"""Answers to approval requests from outside their chat, and the calls that run after their reply went on.

:func:`answer` serves the "Waiting for you" list and the card in the chat. While the reply still waits, the answer
goes to it. Otherwise the call is parked (``services/chat_approvals.py``): Approve runs exactly the stored call once,
on a thread of its own, under the same rules as in a chat turn (offered to this user, not switched Off), and the
conversation goes on with the outcome.
"""

from __future__ import annotations

import logging
import threading
from typing import Literal

from sqlalchemy.orm import Session

from janus import database, event_logger, models, tool_policy
from janus.agent_toolboxes.remote_mcp import chat_allowed_tool_ids
from janus.agent_toolboxes.shared import human_approved_call
from janus.agent_tools import build_managed_registry
from janus.capability_profile import user_connected_capabilities
from janus.runtime_adapter import TASK_MODE_ALLOWED_TOOL_IDS, RuntimeAdapter
from janus.services import chat_approvals, chat_threads, live_chats, tool_call_scope
from janus.services.tool_call_events import history_output, render_output

logger = logging.getLogger("janus")

Decision = Literal["approve", "deny", "always"]

_INTERRUPTED = (
    "ERROR: {tool} failed: Janus restarted while it ran, so nobody knows whether it finished. Check before you try "
    "again, and tell the user."
)


class ApprovalGoneError(LookupError):
    """The request does not wait any more, or is not the user's."""


def answer(db: Session, user_id: int, approval_id: int, decision: Decision) -> None:
    """Apply the user's answer to a waiting request (worker threads only)."""
    row = chat_approvals.owned(db, user_id, approval_id)
    if row is None:
        raise ApprovalGoneError("this request no longer waits")
    session = live_chats.get(user_id, int(row.conversation_id))
    if session is not None and session.decide(str(row.call_id), decision):
        return
    _answer_parked(db, row, decision)


def answer_parked_call(db: Session, user_id: int, conversation_id: int, call_id: str, decision: Decision) -> bool:
    """Answer a request whose reply went on, by its call; whether it still waited."""
    row = next(
        (row for row in chat_approvals.waiting(db, user_id, conversation_id) if row.call_id == call_id),
        None,
    )
    if row is None:
        return False
    try:
        _answer_parked(db, row, decision)
    except ApprovalGoneError:
        return False
    return True


def _answer_parked(db: Session, row: models.ChatApproval, decision: Decision) -> None:
    approval_id, user_id, conversation_id = int(row.id), int(row.user_id), int(row.conversation_id)
    status = chat_approvals.DENIED if decision == "deny" else chat_approvals.RUNNING
    if not chat_approvals.start(db, approval_id, status):
        raise ApprovalGoneError("this request no longer waits")
    if decision == "deny":
        _go_on(user_id, conversation_id)
        return
    threading.Thread(
        target=_run, args=(approval_id, decision == "always"), name=f"approved-call-{approval_id}", daemon=True
    ).start()


def _go_on(user_id: int, conversation_id: int) -> None:
    if chat_threads.runner is not None:
        chat_threads.runner.start(user_id, conversation_id, again=True)


def _run(approval_id: int, always: bool) -> None:
    """Run one approved call and let its conversation go on."""
    db = database.SessionLocal()
    try:
        row = db.get(models.ChatApproval, approval_id)
        if row is None:
            return
        user_id, conversation_id = int(row.user_id), int(row.conversation_id)
        owner_token = event_logger.bind_owner(user_id)
        try:
            result = _call(db, row, always=always)
        except Exception as error:  # noqa: BLE001 - whatever went wrong, the conversation must hear of it
            logger.exception("Approved call %s failed", approval_id)
            result = f"ERROR: {row.tool_name} failed: {error.__class__.__name__}"
        finally:
            event_logger.release_owner(owner_token)
        db.rollback()  # a failed tool may leave the session unusable
        _keep_result(db, approval_id, result)
        _go_on(user_id, conversation_id)
    finally:
        db.close()


def _keep_result(db: Session, approval_id: int, result: str) -> None:
    db.query(models.ChatApproval).filter(models.ChatApproval.id == approval_id).update(
        {models.ChatApproval.status: chat_approvals.RAN, models.ChatApproval.result: history_output(result)},
        synchronize_session=False,
    )
    db.commit()


def _call(db: Session, row: models.ChatApproval, *, always: bool) -> str:
    """What the tool answered; the tool is built anew, so whatever changed since the user was asked applies."""
    user = db.get(models.User, row.user_id)
    if user is None:
        raise ApprovalGoneError("the user is gone")
    tool_id, tool_name, conversation_id = str(row.tool_id), str(row.tool_name), int(row.conversation_id)
    args = chat_approvals.args_of(row)
    adapter = RuntimeAdapter(db, user, registry=build_managed_registry(db, user))
    entries = adapter.registry.entries()
    refused = f"BLOCKED: {tool_name} was not run because"
    if tool_id in tool_policy.chat_withheld_tool_ids(db, user.id, entries):
        return f"{refused} the user switched it off in chat since you asked. Nothing was changed."
    if always:
        entry = next((entry for entry in entries if entry.id == tool_id), None)
        if entry is not None:
            tool_policy.update_policy(db, user.id, tool_id, chat_mode=tool_policy.CHAT_MODE_ALWAYS, entry=entry)
    prepared = adapter.prepare_step(
        task_id=f"chat-conversation-{conversation_id}",
        step_id=f"chat-conversation-{conversation_id}::approval-{row.id}",
        objective="Run the call the user approved",
        requested_tool_ids=(tool_id,),
        task_mode="chat",
        allowed_tool_ids=chat_allowed_tool_ids(TASK_MODE_ALLOWED_TOOL_IDS["chat"], adapter.registry),
        granted_capabilities=user_connected_capabilities(db, user),
        confirmed_tool_ids=frozenset({tool_id}),
        conversation_id=conversation_id,
        guard_tool_errors=True,
    )
    tool = next((tool for tool in prepared.tools if tool.name == tool_name), None)
    if tool is None:
        return f"{refused} it is not available any more. Nothing was changed."
    db.commit()  # tools write through sessions of their own
    with human_approved_call(), tool_call_scope.during_call(str(row.call_id)):
        return render_output(tool.invoke(args))


def recover() -> None:
    """After a start: settle the calls a restart interrupted, and tell every conversation that has not heard yet."""
    with database.SessionLocal() as db:
        row = models.ChatApproval
        unheard = set()
        for approval in db.query(row).filter(row.status != chat_approvals.WAITING).all():
            if approval.status == chat_approvals.RUNNING:
                approval.status = chat_approvals.RAN
                approval.result = _INTERRUPTED.format(tool=approval.tool_name)
            unheard.add((int(approval.user_id), int(approval.conversation_id)))
        db.commit()
    for user_id, conversation_id in unheard:
        _go_on(user_id, conversation_id)


__all__ = ["ApprovalGoneError", "Decision", "answer", "answer_parked_call", "recover"]
