"""Regression tests for outgoing email service behavior."""

import base64
import json
import smtplib
from email import message_from_bytes, policy
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from janus import models, security
from janus.connectors.microsoft_graph import MicrosoftGraphClient
from janus.services import mailbox_oauth_service, mailbox_service, oauth_connection_service
from janus.services.email_sender import EmailSender
from janus.services.email_service import EmailService


def _make_account(
    db,
    *,
    email: str = "sender@example.com",
    username: str = "sender-user",
    imap_server: str = "imap.example.com",
) -> models.EmailAccount:
    """Create and persist an active email account, owned by a fresh user, for SMTP tests."""
    owner = models.User(username=f"owner-{email}", hashed_password="x")
    db.add(owner)
    db.flush()
    account = models.EmailAccount(
        user_id=owner.id,
        name=f"Mail {email}",
        email=email,
        username=username,
        imap_server=imap_server,
        imap_port=993,
        password=security.security_service.encrypt("smtp-secret"),
        is_active=True,
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def test_send_email_takes_no_smtp_server_from_the_caller(db):
    """The account's password only ever goes to the account's own SMTP server, never a caller's choice."""
    account = _make_account(db, imap_server="outlook.office365.com")

    with pytest.raises(TypeError):
        EmailSender(db).send(  # type: ignore[call-arg]
            user_id=account.user_id, to=["x@example.com"], subject="s", body="b", smtp_server="evil.example"
        )


def test_resolve_smtp_host_maps_outlook_office365_accounts(db):
    """Office365/Outlook IMAP hosts should map to the correct SMTP server."""
    account = _make_account(
        db,
        email="sender@contoso.com",
        username="sender@contoso.com",
        imap_server="outlook.office365.com",
    )

    host = EmailSender(db)._resolve_smtp_host(account)

    assert host == "smtp.office365.com"


def test_resolve_smtp_host_uses_safe_imap_prefix_fallback(db):
    """Unknown IMAP hosts should keep the conservative imap->smtp prefix fallback."""
    account = _make_account(db, imap_server="imap.example.com")

    host = EmailSender(db)._resolve_smtp_host(account)

    assert host == "smtp.example.com"


@pytest.mark.parametrize(
    ("smtp_attr", "failing_stage", "error"),
    [
        ("SMTP", "connect", OSError("connection timed out")),
        ("SMTP", "login", smtplib.SMTPAuthenticationError(535, b"bad credentials")),
    ],
)
def test_send_email_wraps_transport_errors_and_logs_warning(db, monkeypatch, smtp_attr, failing_stage, error):
    """SMTP and network failures should be logged once and surfaced as a stable ValueError."""
    account = _make_account(db)
    logged: list[tuple[object, str, str, dict[str, object] | None]] = []
    owners: list[int | None] = []

    class FailingSMTP:
        def __init__(self, host, port, timeout):
            if failing_stage == "connect":
                raise error

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def ehlo(self):
            return None

        def starttls(self, context=None):
            return None

        def login(self, username, password):
            if failing_stage == "login":
                raise error

        def send_message(self, message, from_addr, to_addrs):
            raise AssertionError("send_message should not be reached when the transport already failed")

    monkeypatch.setattr(f"janus.services.email_sender.smtplib.{smtp_attr}", FailingSMTP)
    monkeypatch.setattr(
        "janus.services.email_sender.event_logger.log",
        lambda *args, user_id=None: (logged.append(args), owners.append(user_id)),
    )

    with pytest.raises(ValueError, match=EmailSender._EMAIL_SEND_FAILURE_MESSAGE):
        EmailSender(db).send(
            user_id=account.user_id,
            to=["recipient@example.com"],
            subject="Hello from Janus",
            body="This is a test email.",
            account_id=account.id,
        )

    assert len(logged) == 1
    assert owners == [account.user_id], "the warning belongs to the sending account's owner (JAN-272)"
    event_type, source, message, details = logged[0]
    assert event_type == models.EventType.WARNING
    assert source == "EmailService"
    assert message == "Failed to send outgoing email."
    assert details == {
        "account_id": account.id,
        "smtp_server": "smtp.example.com",
        "smtp_port": 587,
        "error_type": type(error).__name__,
        "error": str(error),
    }


def test_serialize_emails_skips_topic_badges_when_topic_tables_are_unavailable():
    """Email payloads should still serialize on pre-topic-tracking schemas."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    try:
        models.User.__table__.create(bind=engine)
        models.EmailAccount.__table__.create(bind=engine)
        models.EmailRecord.__table__.create(bind=engine)

        db = session_local()
        user = models.User(username="legacy", hashed_password="hash")
        db.add(user)
        db.flush()
        account = models.EmailAccount(name="Legacy", email="legacy@test.com", password="hash", user_id=user.id)
        db.add(account)
        db.flush()

        email = models.EmailRecord(
            account_id=account.id,
            message_id="legacy-preview",
            subject="Legacy preview",
            sender="legacy@test.com",
            snippet="Preview text",
            priority=models.Priority.DIGEST,
        )
        db.add(email)
        db.commit()

        payload = EmailService(db).serialize_emails([email], user=user)

        assert payload == [
            {
                "id": email.id,
                "account_id": account.id,
                "message_id": "legacy-preview",
                "imap_uid": None,
                "graph_message_id": None,
                "subject": "Legacy preview",
                "sender": "legacy@test.com",
                "received_at": email.received_at,
                "snippet": "Preview text",
                "body": None,
                "priority": models.Priority.DIGEST,
                "reasoning": None,
                "classification_confidence": None,
                "is_read": False,
                "notified": False,
                "needs_reply": False,
                "corrected_at": None,
                "corrected_from": None,
                "conversation_key": None,
                "topics": [],
            }
        ]
    finally:
        db.close()
        engine.dispose()


class _RecordingSMTP:
    """Stands in for ``smtplib.SMTP`` and keeps what was sent."""

    sent: list[dict] = []

    def __init__(self, host, port, timeout):
        self.entry = {"host": host, "port": port}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def ehlo(self):
        return None

    def starttls(self, context=None):
        self.entry["tls"] = context is not None

    def login(self, username, password):
        self.entry["login"] = (username, password)

    def auth(self, mechanism, authobject):
        self.entry["auth"] = (mechanism, authobject(), authobject(b"challenge"))

    def send_message(self, message, from_addr, to_addrs):
        self.entry.update(message=message, from_addr=from_addr, to_addrs=to_addrs)
        self.sent.append(self.entry)


@pytest.fixture
def smtp_sent(monkeypatch):
    """Routes outgoing SMTP into a list."""
    monkeypatch.setattr(_RecordingSMTP, "sent", [])
    monkeypatch.setattr("janus.services.email_sender.smtplib.SMTP", _RecordingSMTP)
    return _RecordingSMTP.sent


def _make_oauth_account(db, provider: str, **kwargs) -> models.EmailAccount:
    account = _make_account(db, email=f"me@{provider}.example", username=f"me@{provider}.example", **kwargs)
    connection = oauth_connection_service.upsert_connection(
        db, account.user_id, provider, account_email=account.email, credentials="{}", scopes=[]
    )
    db.flush()
    account.auth_type = provider
    account.password = None
    account.connection_id = connection.id
    db.commit()
    return account


def _received(db, account: models.EmailAccount, message_id: str | None) -> models.EmailRecord:
    record = models.EmailRecord(
        account_id=account.id, message_id=message_id, subject="Lunch?", sender="ada@example.com", snippet="", body=""
    )
    db.add(record)
    db.commit()
    return record


def test_google_mailbox_sends_over_gmail_smtp_with_its_token(db, monkeypatch, smtp_sent):
    """The token only ever goes to Gmail's own server, whatever IMAP host the row names."""
    account = _make_oauth_account(db, "google", imap_server="imap.evil.example")
    monkeypatch.setattr(
        oauth_connection_service, "google_credentials", lambda db, connection: SimpleNamespace(token="tok")
    )

    result = EmailSender(db).send(user_id=account.user_id, to=["ada@example.com"], subject="Hi", body="Hello")

    [sent] = smtp_sent
    assert (sent["host"], sent["port"], sent["tls"]) == ("smtp.gmail.com", 587, True)
    assert sent["auth"] == ("XOAUTH2", "user=me@google.example\x01auth=Bearer tok\x01\x01", "")
    assert "login" not in sent
    assert sent["message"]["In-Reply-To"] is None
    assert result["status"] == "sent"
    assert result["in_thread"] is False
    assert "tok" not in str(result)


def test_reply_stays_in_the_thread_and_uses_the_receiving_mailbox(db, smtp_sent):
    """A reply needs no account id and carries the original's Message-ID unfolded, however long it is."""
    account = _make_account(db)
    second = _make_account(db, email="second@example.com")
    second.user_id = account.user_id
    long_id = "<" + "AM0PR04MB1234567890" * 8 + "@prod.outlook.com>"
    record = _received(db, second, long_id)

    result = EmailSender(db).send(
        user_id=account.user_id,
        to=["ada@example.com"],
        subject="Re: Lunch?",
        body="Gern, bis später",
        bcc=["hidden@example.com"],
        reply_to_email_id=record.id,
    )

    [sent] = smtp_sent
    assert result["from"] == "second@example.com"
    assert result["in_thread"] is True
    assert sent["to_addrs"] == ["ada@example.com", "hidden@example.com"]
    raw = sent["message"].as_bytes().decode()
    assert f"In-Reply-To: {long_id}\r\n" in raw
    assert f"References: {long_id}\r\n" in raw


@pytest.mark.parametrize("message_id", [None, "", "no-brackets", "<a@b> <c@d>", "<a@b>\r\nBcc: evil@example.com"])
def test_reply_to_a_mail_with_an_unusable_message_id_is_sent_outside_the_thread(db, smtp_sent, message_id):
    """The Message-ID is the sender's text, so a malformed one never reaches a header."""
    account = _make_account(db)
    record = _received(db, account, message_id)

    result = EmailSender(db).send(
        user_id=account.user_id, to=["ada@example.com"], subject="Re: x", body="b", reply_to_email_id=record.id
    )

    assert result["in_thread"] is False
    assert smtp_sent[0]["message"]["In-Reply-To"] is None
    assert smtp_sent[0]["message"]["Bcc"] is None


def test_reply_to_another_users_mail_answers_like_a_missing_one(db, smtp_sent):
    """A foreign email id must not leak its thread or account."""
    account = _make_account(db)
    foreign = _received(db, _make_account(db, email="other@example.com"), "<a@b>")

    with pytest.raises(ValueError, match=f"email {foreign.id} not found"):
        EmailSender(db).send(
            user_id=account.user_id, to=["x@example.com"], subject="s", body="b", reply_to_email_id=foreign.id
        )
    assert smtp_sent == []


def _graph(monkeypatch, response: httpx.Response | Exception) -> list[httpx.Request]:
    requests: list[httpx.Request] = []

    def handler(request):
        requests.append(request)
        if isinstance(response, Exception):
            raise response
        return response

    client = MicrosoftGraphClient(lambda: "tok", transport=httpx.MockTransport(handler))
    monkeypatch.setattr(mailbox_oauth_service, "microsoft_send_client", lambda db, account: client)
    return requests


def test_outlook_mailbox_sends_new_mail_over_graph(db, monkeypatch, smtp_sent):
    """A new mail goes out as JSON with every recipient, and SMTP is never touched."""
    account = _make_oauth_account(db, "microsoft")
    requests = _graph(monkeypatch, httpx.Response(202))

    result = EmailSender(db).send(
        user_id=account.user_id, to=["ada@example.com"], subject="Hi", body="Line 1\nLine 2", bcc=["b@example.com"]
    )

    message = json.loads(requests[0].content)["message"]
    assert requests[0].url.path == "/v1.0/me/sendMail"
    assert message["body"]["content"] == "Line 1\nLine 2"
    assert message["bccRecipients"] == [{"emailAddress": {"address": "b@example.com"}}]
    assert result["from"] == "me@microsoft.example"
    assert smtp_sent == []


def test_outlook_reply_is_sent_as_mime_with_thread_headers(db, monkeypatch):
    """Graph's JSON form refuses In-Reply-To, so a reply goes out as base64 MIME to exactly the named people."""
    account = _make_oauth_account(db, "microsoft")
    record = _received(db, account, "<orig@example.com>")
    requests = _graph(monkeypatch, httpx.Response(202))

    result = EmailSender(db).send(
        user_id=account.user_id,
        to=["ada@example.com"],
        subject="Re: Lunch?",
        body="Schöne Grüße",
        reply_to_email_id=record.id,
    )

    assert requests[0].headers["content-type"] == "text/plain"
    message = message_from_bytes(base64.b64decode(requests[0].content), policy=policy.default)
    assert message["In-Reply-To"] == "<orig@example.com>"
    assert message["To"] == "ada@example.com"
    assert message.get_content().strip() == "Schöne Grüße"
    assert result["in_thread"] is True


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (httpx.Response(403, json={"error": {"message": "Access is denied"}}), "did not send"),
        (httpx.ConnectError("down"), "Check Sent Items"),
    ],
)
def test_outlook_send_failure_is_logged_and_explained(db, monkeypatch, response, expected):
    """A refusal is final; without an answer the mail may be out, so Janus must not suggest a blind retry."""
    account = _make_oauth_account(db, "microsoft")
    _graph(monkeypatch, response)
    logged = []
    monkeypatch.setattr("janus.services.email_sender.event_logger.log", lambda *args, **kwargs: logged.append(args))

    with pytest.raises(ValueError, match=expected):
        EmailSender(db).send(user_id=account.user_id, to=["a@example.com"], subject="s", body="b")
    assert len(logged) == 1


def test_disconnected_oauth_mailbox_reports_the_reconnect_message(db, monkeypatch, smtp_sent):
    """A mailbox whose connection is gone says so instead of failing as an SMTP error."""
    account = _make_oauth_account(db, "google")
    account.connection_id = None
    db.commit()
    monkeypatch.setattr("janus.services.email_sender.event_logger.log", lambda *args, **kwargs: None)

    with pytest.raises(ValueError, match="Google is disconnected"):
        EmailSender(db).send(user_id=account.user_id, to=["a@example.com"], subject="s", body="b")
    assert smtp_sent == []


def test_ambiguous_sender_names_the_choices(db):
    """With several mailboxes the error lists the ids, so the agent can pick one."""
    account = _make_account(db)
    second = _make_oauth_account(db, "google")
    second.user_id = account.user_id
    db.commit()

    with pytest.raises(ValueError, match=rf"{account.id} \(sender@example.com\), {second.id} \(me@google.example\)"):
        EmailSender(db).send(user_id=account.user_id, to=["a@example.com"], subject="s", body="b")


def test_update_ignores_server_and_identity_fields_on_oauth_mailboxes(db):
    """A PATCH cannot repoint an OAuth mailbox's server or identity (its token would follow)."""
    account = _make_account(db, email="oauth2@example.com")
    account.auth_type = "microsoft"
    db.commit()

    updated = mailbox_service.update_account_for_user(
        db, account.id, account.user_id, {"imap_server": "evil.example.com", "username": "x", "name": "Renamed"}
    )

    assert updated.imap_server == "imap.example.com"
    assert updated.username == "sender-user"
    assert updated.name == "Renamed"
