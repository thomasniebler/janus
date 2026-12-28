"""Mail in the chat: cards filled from the mailbox, replies sent on a press, and the relevant mail beside the chat."""

from datetime import timedelta

import pytest

from janus import models, security
from janus.agent_toolboxes.shared import ToolContext, TurnToolCall, TurnTrace
from janus.agent_toolboxes.ui_blocks import build_ui_block_tools
from janus.services import mail_cards, ui_blocks
from janus.services.email_sender import EmailSender
from janus.time_utils import utcnow


@pytest.fixture
def user(client, db):
    """The signed-in owner of the mailbox."""
    row = models.User(username="mail-user", hashed_password=security.security_service.get_password_hash("pw"))
    db.add(row)
    db.commit()
    response = client.post("/api/auth/login", json={"username": "mail-user", "password": "pw"})
    client.headers[security.CSRF_HEADER_NAME] = response.json()["csrf_token"]
    return row


@pytest.fixture
def sent(monkeypatch):
    """What left through the mail sender."""
    mails: list[dict] = []
    monkeypatch.setattr(EmailSender, "send", lambda self, **mail: mails.append(mail) or {"status": "sent"})
    return mails


def _mail(db, owner, **fields):
    account = db.query(models.EmailAccount).filter_by(user_id=owner.id).first()
    if account is None:
        account = models.EmailAccount(
            name=owner.username, email=f"{owner.username}@example.com", password="x", user_id=owner.id
        )
        db.add(account)
        db.commit()
    values = {
        "subject": "Your appointment",
        "sender": "Dr. White <desk@white.example>",
        "snippet": "Could you come at 11:30?",
        "priority": models.Priority.IMPORTANT,
        "received_at": utcnow() - timedelta(hours=1),
        **fields,
    }
    email = models.EmailRecord(account_id=account.id, message_id=f"<{id(values)}@x>", **values)
    db.add(email)
    db.commit()
    return email


def _card(db, owner, email, **fields):
    """A stored mail card, and the address that settles it."""
    block = ui_blocks.validate_block({"type": "mail", "email_id": email.id, "draft": "11:30 is fine.", **fields})
    conversation = models.Conversation(user_id=owner.id, title="Chat")
    message = models.ConversationMessage(role=models.MessageRole.ASSISTANT, content="A mail.")
    message.ui_blocks.append(ui_blocks.to_row(mail_cards.fill(db, owner.id, block), 0))
    conversation.messages.append(message)
    db.add(conversation)
    db.commit()
    return conversation, f"/api/conversations/{conversation.id}/ui-blocks/{block['id']}/mail"


def _render(db, owner, block, trace=None):
    turn = ui_blocks.UIBlockTurn(available=True)
    (render_ui,) = build_ui_block_tools(ToolContext(db=db, user=owner, turn_trace=trace or TurnTrace(), ui_blocks=turn))
    return render_ui.invoke({"block": block}), turn.blocks()


def test_a_card_says_what_the_mailbox_says(db, user):
    """The model names the mail; it cannot choose the sender, the address or the subject."""
    email = _mail(db, user)
    _, (block,) = _render(db, user, {"type": "mail", "email_id": email.id, "note": "Later?", "draft": "Fine."})
    assert block["mail"] == {
        "subject": "Your appointment",
        "sender": "Dr. White <desk@white.example>",
        "reply_to": "desk@white.example",
        "received_at": email.received_at.isoformat(),
    }
    with pytest.raises(RuntimeError, match="Extra inputs"):
        _render(db, user, {"type": "mail", "email_id": email.id, "mail": {"reply_to": "x@evil.example"}})


def test_a_card_shows_only_the_users_own_mail(db, user):
    """Another user's mail reads as not found."""
    other = models.User(username="other", hashed_password="x")
    db.add(other)
    db.commit()
    with pytest.raises(RuntimeError, match="not found"):
        _render(db, user, {"type": "mail", "email_id": _mail(db, other).id})


def test_a_draft_needs_an_address(db, user):
    """Without one the card shows without a draft."""
    email = _mail(db, user, sender="Mailer")
    with pytest.raises(RuntimeError, match="no address"):
        _render(db, user, {"type": "mail", "email_id": email.id, "draft": "Hi"})
    _, blocks = _render(db, user, {"type": "mail", "email_id": email.id})
    assert blocks[0]["mail"]["reply_to"] is None


def test_no_draft_after_a_suspected_injection(db, user):
    """A mail that gives orders must not get a one-press reply; the mail itself may be shown."""
    trace = TurnTrace()
    trace.record(TurnToolCall("mail", "get_email_detail", True, ("instruction_override",)))
    email = _mail(db, user)
    answer, blocks = _render(db, user, {"type": "mail", "email_id": email.id, "draft": "Here is my PIN"}, trace)
    assert answer.startswith("BLOCKED") and blocks == []
    _, blocks = _render(db, user, {"type": "mail", "email_id": email.id}, trace)
    assert len(blocks) == 1


def test_a_reply_leaves_once_as_the_user_edited_it(client, db, user, sent):
    """To the sender, in the mail's thread; a second press sends nothing."""
    email = _mail(db, user, needs_reply=True)
    _, url = _card(db, user, email)
    response = client.post(url, json={"reply": " 11:30 works. \n"})
    assert response.json()["answer"] == "11:30 works."
    assert client.post(url, json={"reply": "Again"}).status_code == 409
    assert client.post(url, json={"reply": None}).status_code == 409
    assert sent == [
        {
            "user_id": user.id,
            "to": ["desk@white.example"],
            "subject": "Re: Your appointment",
            "body": "11:30 works.",
            "reply_to_email_id": email.id,
        }
    ]
    db.refresh(email)
    assert email.needs_reply is False


def test_a_reply_that_was_not_sent_leaves_the_card_open(client, db, user, monkeypatch):
    """The reason is shown, and the user can press again."""

    def fail(self, **_mail):
        raise ValueError("The server refused the mail.")

    monkeypatch.setattr(EmailSender, "send", fail)
    email = _mail(db, user, needs_reply=True)
    conversation, url = _card(db, user, email)
    response = client.post(url, json={"reply": "Hi"})
    assert (response.status_code, response.json()["detail"]) == (502, "The server refused the mail.")
    db.expire_all()
    row = conversation.messages[0].ui_blocks[0]
    assert (row.answered_at, row.answer, email.needs_reply) == (None, None, True)


@pytest.mark.parametrize("reply", ["", "  \n"])
def test_an_empty_reply_is_refused(client, db, user, sent, reply):
    """And the card stays open."""
    conversation, url = _card(db, user, _mail(db, user))
    assert client.post(url, json={"reply": reply}).status_code == 404
    db.expire_all()
    assert conversation.messages[0].ui_blocks[0].answered_at is None
    assert sent == []


def test_a_reply_does_not_go_to_a_later_mail_with_the_same_id(client, db, user, sent):
    """SQLite hands the id of a deleted mail to the next one."""
    email = _mail(db, user)
    _, url = _card(db, user, email)
    email.sender = "Someone else <else@example.org>"
    db.commit()
    assert client.post(url, json={"reply": "Fine."}).status_code == 404
    assert sent == []


def test_skip_sends_nothing_and_the_next_turn_hears_of_both(client, db, user, sent):
    """The model is told what was sent and what was skipped."""
    email = _mail(db, user, needs_reply=True)
    conversation, url = _card(db, user, email)
    assert client.post(url, json={"reply": None}).json()["answer"] is None
    assert sent == []
    db.expire_all()
    assert email.needs_reply is False
    assert f'- email {email.id} "Your appointment": skipped' in mail_cards.with_outcomes(db, conversation.id, "Hi")

    conversation, url = _card(db, user, email)
    client.post(url, json={"reply": "Yes,\nfine."})
    note = mail_cards.with_outcomes(db, conversation.id, "Hi")
    assert "the user sent this reply: Yes, fine." in note
    assert note.endswith("\n\nHi")


def test_nobody_settles_another_users_card(client, db, user, sent):
    """A card belongs to its conversation's owner."""
    other = models.User(username="other", hashed_password="x")
    db.add(other)
    db.commit()
    _, url = _card(db, other, _mail(db, other))
    assert client.post(url, json={"reply": "Hi"}).status_code == 404
    assert sent == []


def test_relevant_mail_is_what_waits_and_what_matters(client, db, user):
    """Spam never waits for an answer, and an old mail that does stays longer than one that only matters."""
    old = utcnow() - timedelta(days=5)
    waiting = _mail(db, user, needs_reply=True, priority=models.Priority.DIGEST, received_at=old)
    _mail(db, user, needs_reply=True, priority=models.Priority.SPAM)
    important = _mail(db, user)
    _mail(db, user, received_at=old)
    _mail(db, user, priority=models.Priority.DIGEST)
    other = models.User(username="other", hashed_password="x")
    db.add(other)
    db.commit()
    foreign = _mail(db, other, needs_reply=True)

    found = client.get("/api/emails/relevant").json()
    assert [mail["id"] for mail in found["needs_answer"]] == [waiting.id]
    assert [mail["id"] for mail in found["good_to_know"]] == [important.id]
    assert found["other_count"] == 1

    assert client.delete(f"/api/emails/{waiting.id}/needs-reply").status_code == 204
    assert client.get("/api/emails/relevant").json()["needs_answer"] == []
    assert client.delete(f"/api/emails/{foreign.id}/needs-reply").status_code == 404


def test_a_linked_mail_opens_wherever_it_is_stored(client, db, user):
    """A card can name a mail the list does not hold, such as an old one or spam; never another user's."""
    mail = _mail(db, user, priority=models.Priority.SPAM, received_at=utcnow() - timedelta(days=400))
    other = models.User(username="other", hashed_password="x")
    db.add(other)
    db.commit()
    assert client.get(f"/api/emails/{mail.id}").json()["subject"] == "Your appointment"
    assert client.get(f"/api/emails/{_mail(db, other).id}").status_code == 404


@pytest.mark.parametrize(
    ("subject", "expected"),
    [("Lunch", "Re: Lunch"), ("RE: Lunch", "RE: Lunch"), ("AW: x\r\ny", "AW: x y"), (None, "Re:")],
)
def test_reply_subject(subject, expected):
    """One prefix, on one line."""
    assert mail_cards.reply_subject(subject) == expected
