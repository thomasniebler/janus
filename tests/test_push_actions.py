"""Answering from a notification: which buttons a push carries, and what a pressed button may do."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from thread_fixtures import main_chat, wait_until
from thread_fixtures import model as model
from thread_fixtures import user as user

from janus import models, push_actions, security
from janus.agent_tools import DEFAULT_TOOL_REGISTRY
from janus.services import chat_approvals, chat_questions, push_buttons, web_push
from janus.services.push_subscription_service import PushSubscriptionService
from janus.time_utils import utcnow

pytestmark = pytest.mark.usefixtures("file_database")

NOON = datetime.now(UTC).replace(hour=12, minute=0, second=0, microsecond=0, tzinfo=None)
ENTRY = next(entry for entry in DEFAULT_TOOL_REGISTRY.entries() if entry.id == "planner.local.write")
URL = "/api/push/actions"


class Phone:
    """A subscribed device: runs checks and keeps the payloads it was sent."""

    def __init__(self, db, user, endpoint: str = "https://push.example/phone") -> None:
        """Subscribe and take the baseline at noon."""
        self.db, self.user = db, user
        self.record = models.PushSubscription(user_id=user.id, name="Phone", endpoint=endpoint, p256dh="k", auth="a")
        db.add(self.record)
        db.commit()
        self.check(NOON)

    def check(self, now: datetime) -> list[dict]:
        """Run one check; return the payloads that went out."""
        shown: list[dict] = []

        def send(_endpoint, _p256dh, _auth, message) -> web_push.PushResult:
            shown.append(message)
            return web_push.PushResult(ok=True)

        PushSubscriptionService(self.db).notify_new_items(self.user, send, now=now)
        return shown


def _asking_thread(db, user, main: int, options, *, title: str = "Which quote?") -> models.ConversationUIBlock:
    """A thread whose newest message asks something; returns the question."""
    thread = models.Conversation(user_id=user.id, parent_id=main, title="Compare quotes", unread=True)
    asked = models.ConversationMessage(role=models.MessageRole.ASSISTANT, content="Here they are.", created_at=utcnow())
    chat_questions.add_question(asked, title, options)
    thread.messages.append(asked)
    db.add(thread)
    db.commit()
    return asked.ui_blocks[0]


def _question_push(phone: Phone) -> dict:
    (message,) = [
        message for message in phone.check(NOON + timedelta(minutes=1)) if message["tag"].startswith("question")
    ]
    return message


def test_a_question_with_two_answers_is_pushed_with_its_answers_and_skip(client, db, user):
    """The payload names the buttons and carries a token; the tag still names the question."""
    phone = Phone(db, user)
    question = _asking_thread(db, user, main_chat(client), ["Yes, send it", "No"])

    message = _question_push(phone)

    assert message["tag"] == f"question:{question.id}"
    assert message["actions"] == [
        {"action": "answer-0", "title": "Yes, send it"},
        {"action": "answer-1", "title": "No"},
        {"action": "skip", "title": "Skip"},
    ]
    claims = security.security_service.decode_token(message["action_token"])
    assert (claims["purpose"], claims["uid"], claims["device"], claims["kind"], claims["item"]) == (
        "push-action",
        user.id,
        phone.record.id,
        "question",
        question.id,
    )
    assert "sub" not in claims


def test_a_question_with_many_answers_and_other_notices_carry_no_buttons(client, db, user):
    """Three answers do not fit; they are picked in the app."""
    phone = Phone(db, user)
    _asking_thread(db, user, main_chat(client), ["One", "Two", "Three"])

    message = _question_push(phone)

    assert "actions" not in message and "action_token" not in message
    assert push_buttons.for_notice(db, user.id, phone.record.id, "reply:3:9") == {}
    assert push_buttons.for_notice(db, user.id, phone.record.id, "question:not-a-number") == {}


def test_a_long_answer_is_cut_for_the_button():
    """A button has little room."""
    assert len(push_buttons._short("x" * 90)) == push_buttons.TITLE_CHARS
    assert push_buttons._short("  Yes,\n please  ") == "Yes, please"


def test_pressing_an_answer_settles_the_question_without_a_session(client, db, user, model):
    """No cookie and no CSRF header: the token alone answers, and only once.

    The answer starts the thread's reply on another thread; the scripted model lets it finish before the checks.
    """
    phone = Phone(db, user)
    question = _asking_thread(db, user, main_chat(client), ["Yes", "No"])
    token = _question_push(phone)["action_token"]
    client.cookies.clear()
    client.headers.pop(security.CSRF_HEADER_NAME, None)

    answer = client.post(URL, json={"token": token, "action": "answer-1"})

    assert answer.status_code == 204
    thread_id = question.message.conversation_id
    messages = db.query(models.ConversationMessage).filter_by(conversation_id=thread_id)
    wait_until(lambda: db.expire_all() or messages.count() >= 3)  # the question, the answer, the thread's reply
    stored = db.get(models.ConversationUIBlock, question.id)
    assert stored.answer == "No" and stored.answered_at is not None
    said = [
        message.content for message in stored.message.conversation.messages if message.role == models.MessageRole.USER
    ]
    assert said == ["Which quote? No"]
    # A second press, or the other button, changes nothing.
    assert client.post(URL, json={"token": token, "action": "answer-0"}).status_code == 409
    db.expire_all()
    assert db.get(models.ConversationUIBlock, question.id).answer == "No"


def test_skip_closes_the_question_without_an_answer(client, db, user):
    """Skip is an answer of its own."""
    phone = Phone(db, user)
    question = _asking_thread(db, user, main_chat(client), ["Yes", "No"])
    token = _question_push(phone)["action_token"]

    assert client.post(URL, json={"token": token, "action": "skip"}).status_code == 204

    db.expire_all()
    stored = db.get(models.ConversationUIBlock, question.id)
    assert stored.answered_at is not None and stored.answer is None


@pytest.mark.parametrize("action", ["answer-7", "answer-x", "approve", "always", "delete"])
def test_a_button_the_notification_never_had_is_refused(client, db, user, action):
    """The token names the question, not what may be done with it: only its own answers and Skip count."""
    phone = Phone(db, user)
    question = _asking_thread(db, user, main_chat(client), ["Yes", "No"])
    token = _question_push(phone)["action_token"]

    assert client.post(URL, json={"token": token, "action": action}).status_code == 409
    db.expire_all()
    assert db.get(models.ConversationUIBlock, question.id).answered_at is None


def test_a_token_is_bound_to_its_device_purpose_and_time(client, db, user):
    """A session token, a forged or expired token and the token of a removed device answer nothing."""
    phone = Phone(db, user)
    question = _asking_thread(db, user, main_chat(client), ["Yes", "No"])
    token = _question_push(phone)["action_token"]
    create = security.security_service.create_access_token
    claims = {
        "purpose": "push-action",
        "uid": user.id,
        "device": phone.record.id,
        "kind": "question",
        "item": question.id,
    }

    session_token = create({"sub": user.username})
    expired = create(claims, expires_delta=timedelta(seconds=-5))
    other_purpose = create({**claims, "purpose": "session"})
    other_kind = create({**claims, "kind": "conversation"})
    for bad in (session_token, expired, other_purpose, other_kind, token[:-3] + "abc", "x" * 40):
        assert client.post(URL, json={"token": bad, "action": "answer-0"}).status_code == 409

    db.delete(phone.record)
    db.commit()
    assert client.post(URL, json={"token": token, "action": "answer-0"}).status_code == 409
    db.expire_all()
    assert db.get(models.ConversationUIBlock, question.id).answered_at is None


def test_a_token_cannot_answer_another_users_question(client, db, user):
    """The token's user must own the question and the device."""
    phone = Phone(db, user)
    other = models.User(username="other", hashed_password="x")
    db.add(other)
    db.commit()
    theirs = _asking_thread(db, other, main_chat(client), ["Yes", "No"])
    forged = security.security_service.create_access_token(
        {"purpose": "push-action", "uid": user.id, "device": phone.record.id, "kind": "question", "item": theirs.id}
    )

    assert client.post(URL, json={"token": forged, "action": "answer-0"}).status_code == 409
    db.expire_all()
    assert db.get(models.ConversationUIBlock, theirs.id).answered_at is None


def test_an_approval_request_can_be_denied_but_never_allowed_from_a_notification(client, db, user, model):
    """Deny is offered; approve and always are refused even with a valid token."""
    phone = Phone(db, user)
    main = main_chat(client)
    card = {
        "call_id": "call-1",
        "tool_id": ENTRY.id,
        "tool_name": "create_local_task",
        "display_name": ENTRY.display_name,
        "risk_level": "medium",
        "reason": "Create tasks.",
    }
    asked = chat_approvals.ask(user.id, main, card, {"title": "Buy milk"})
    assert asked is not None
    approval = db.query(models.ChatApproval).one()

    extra = push_buttons.for_notice(db, user.id, phone.record.id, f"chat_approval:{approval.id}")
    assert extra["actions"] == [{"action": "deny", "title": "Deny"}]
    for action in ("approve", "always", "answer-0"):
        assert client.post(URL, json={"token": extra["action_token"], "action": action}).status_code == 409
    db.expire_all()
    assert db.get(models.ChatApproval, approval.id).status == chat_approvals.WAITING

    assert client.post(URL, json={"token": extra["action_token"], "action": "deny"}).status_code == 204
    db.expire_all()
    assert db.get(models.ChatApproval, approval.id).status == chat_approvals.DENIED
    assert db.query(models.PlannerTask).count() == 0
    assert client.post(URL, json={"token": extra["action_token"], "action": "deny"}).status_code == 409


def test_perform_is_the_only_way_in(db, user):
    """The module offers applying a button and nothing that mints tokens for a caller."""
    assert push_actions.__all__ == ["PushActionError", "perform"]
