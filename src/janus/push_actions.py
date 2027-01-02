"""Answering from a Web Push notification: buttons under a question or an approval request.

A notification for one open question carries its answers and Skip; one for a waiting tool call carries Deny. The
service worker posts the pressed button with the notification's *action token* to ``POST /api/push/actions``. No
session is involved: a notification can be answered while the app is closed and the session has run out.

The token is what authorizes the answer, so it is narrow:

- signed with the server's secret, for one purpose (it is no session token and a session token is no action token);
- bound to one user, one device (its push subscription) and one question or request;
- valid for a day, and only while that device is still registered (revoking the device ends its tokens);
- it travels only inside the push payload, which is encrypted to the device's keys.

An answer counts once: the question or request itself refuses a second one. Allowing a tool call is deliberately
not offered here. The notification shows a title, not the call's arguments, and allowing must stay a decision made
with the request in view, in a signed-in session (``api/waiting.py``).

See ``docs/docs/tech-spec/background-workers-runtime.md#answering-from-a-notification``.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from janus import parked_approvals
from janus.services import chat_questions
from janus.services.chat_threads import ChatThreadError
from janus.services.push_buttons import ANSWER_PREFIX, APPROVAL, DENY, SKIP, PushActionError, claims


def perform(db: Session, token: str, action: str) -> None:
    """Apply the pressed button; raises :class:`PushActionError` when it cannot count (any more)."""
    user_id, kind, item = claims(db, token)
    if kind == APPROVAL:
        if action != DENY:
            raise PushActionError("a request can only be denied from a notification")
        try:
            parked_approvals.answer(db, user_id, item, "deny")
        except parked_approvals.ApprovalGoneError as error:
            raise PushActionError("this request no longer waits for an answer") from error
        return
    row = chat_questions.owned_question(db, user_id, item)
    if row is None or row.answered_at is not None:
        raise PushActionError("this question is already answered")
    conversation = row.message.conversation
    try:
        if action == SKIP:
            chat_questions.settle(db, conversation, row.block_id, None)
        elif action.startswith(ANSWER_PREFIX) and action[len(ANSWER_PREFIX) :].isdigit():
            chat_questions.answer_from_outside(db, conversation, row.block_id, int(action[len(ANSWER_PREFIX) :]))
        else:
            raise PushActionError("no such answer")
    except (chat_questions.QuestionError, ChatThreadError) as error:
        raise PushActionError(str(error)) from error


__all__ = ["PushActionError", "perform"]
