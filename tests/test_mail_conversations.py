"""Mail conversations: the thread of a mail, the Sent folder, and who waits for whom (#226)."""

from datetime import timedelta
from email.message import EmailMessage

import pytest

from janus import models, security
from janus.mail import conversations, imap_sent, processor, sent
from janus.mail.graph_mail_service import GraphMailMonitor
from janus.mail.incoming_mail import IncomingMail
from janus.services import mailbox_service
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
def account(db, user):
    """The user's mailbox."""
    return _mailbox(db, user)


def _mailbox(db, owner, **fields):
    row = models.EmailAccount(
        **{"name": owner.username, "email": f"{owner.username}@example.com", "password": "x", "user_id": owner.id}
        | fields
    )
    db.add(row)
    db.commit()
    return row


def _stored(db, account, message_id, *, hours_ago=1.0, **fields):
    row = models.EmailRecord(
        **{
            "account_id": account.id,
            "message_id": message_id,
            "sender": "ann@example.org",
            "subject": "Lunch",
            "priority": models.Priority.IMPORTANT,
            "received_at": utcnow() - timedelta(hours=hours_ago),
            "conversation_key": conversations.key(message_id, {}),
        }
        | fields
    )
    db.add(row)
    db.commit()
    return row


def _item(message_id, *, days_ago=3.0, body="Does Tuesday work?", **fields):
    return sent.SentItem(
        **{
            "message_id": message_id,
            "sent_at": utcnow() - timedelta(days=days_ago),
            "subject": "Lunch",
            "body": body,
            "recipients": ("ann@example.org",),
        }
        | fields
    )


def test_a_conversation_is_named_by_its_first_mail():
    """References first, then In-Reply-To, then the mail itself; Outlook names it itself."""
    assert conversations.key("<c@x>", {"References": "<A@x> <b@x>", "In-Reply-To": "<b@x>"}) == "a@x"
    assert conversations.key("<c@x>", {"in-reply-to": "<b@x>"}) == "b@x"
    assert conversations.key("<C@x>", {}) == "c@x"
    assert conversations.key("<c@x>", {"References": "<a@x>"}, "AAQk=") == "graph:AAQk="
    assert conversations.key(None, {}) is None


def test_the_quoted_mail_is_not_the_senders_own_text():
    """A question in the quoted part is the other person's, in English and German mail programs."""
    quoted = "Yes, fine.\n\nOn Mon, 4 Jan 2027, Ann <ann@example.org> wrote:\n> Does Tuesday work?"
    german = "Passt.\n\nAm 04.01.2027 um 10:00 schrieb Ann:\n> Geht Dienstag?"
    outlook = "Ok.\n\nVon: Ann\nGesendet: Montag\nBetreff: Geht Dienstag?"

    assert conversations.own_text(quoted) == "Yes, fine."
    assert not conversations.asks(quoted) and not conversations.asks(german) and not conversations.asks(outlook)
    assert conversations.asks("Fine. And Wednesday?\n> Does Tuesday work?")


def test_a_new_mail_is_stored_with_its_conversation(db, account, monkeypatch):
    """The processor keeps the thread of every mail it files."""
    monkeypatch.setattr(processor.EmailProcessor, "_evaluate_rules", lambda self, mail: models.Priority.DIGEST)
    monkeypatch.setattr(processor.EmailProcessor, "_follow_up", lambda self, step, email, work: None)
    mail = IncomingMail(
        account_id=account.id, sender="ann@example.org", subject="Re: Lunch", body="Yes", message_id="<b@x>",
        headers={"References": "<a@x>"},
    )  # fmt: skip

    assert processor.EmailProcessor(db).process_email(mail).conversation_key == "a@x"


def test_an_answer_from_any_mail_program_settles_the_mail_it_answers(db, account):
    """Regression for #226: a reply written outside Janus left the mail waiting for an answer."""
    asked = _stored(db, account, "<a@x>", needs_reply=True, hours_ago=5)
    legacy = _stored(db, account, "<old@x>", needs_reply=True, hours_ago=5, conversation_key=None)
    later = _stored(db, account, "<a2@x>", needs_reply=True, hours_ago=0.1, conversation_key="a@x")
    other = _stored(db, account, "<z@x>", needs_reply=True, hours_ago=5)

    new = sent.record_all(
        db,
        account,
        [
            _item("<r1@me>", days_ago=0.1, headers={"In-Reply-To": "<a@x>", "References": "<a@x>"}),
            _item("<r2@me>", days_ago=0.1, headers={"In-Reply-To": "<old@x>"}),
            _item("<r1@me>", days_ago=0.1),
        ],
    )

    assert new == 2
    assert (asked.needs_reply, legacy.needs_reply) == (False, False)
    assert later.needs_reply, "a mail that came after the answer still waits"
    assert other.needs_reply


def test_an_answer_never_settles_another_users_mail(db, user, account):
    """Two users in one thread: only the sender's own mail is settled."""
    stranger = models.User(username="other", hashed_password="x")
    db.add(stranger)
    db.commit()
    theirs = _stored(db, _mailbox(db, stranger), "<a@x>", needs_reply=True, hours_ago=5)

    sent.record(db, account, _item("<r@me>", days_ago=0.1, headers={"In-Reply-To": "<a@x>"}))

    assert theirs.needs_reply
    assert sent.waiting_for_them(db, stranger.id) == []


def test_the_user_waits_for_a_question_nobody_answered(db, account):
    """Waiting starts after two quiet days and ends with an answer, a follow-up, a month, or the user's word."""
    for name, fields in {
        "open": {},
        "fresh": {"days_ago": 1},
        "stale": {"days_ago": 40},
        "no-question": {"body": "Thanks, see you then."},
        "answered": {},
        "followed-up": {"days_ago": 6},
        "settled": {},
    }.items():
        sent.record(db, account, _item(f"<{name}@me>", **fields))
    _stored(db, account, "<reply@x>", conversation_key="answered@me", hours_ago=2)
    sent.record(
        db, account, _item("<again@me>", days_ago=4, body="Any news?", headers={"References": "<followed-up@me>"})
    )
    settled = db.query(models.SentMail).filter_by(message_id="<settled@me>").one()
    assert sent.settle(db, account.user_id, settled.id)

    waiting = sent.waiting_for_them(db, account.user_id)

    assert [row.message_id for row in waiting] == ["<open@me>", "<again@me>"]
    assert waiting[0].snippet == "Does Tuesday work?"


def test_the_waiting_routes_show_and_settle_only_the_users_own_mail(client, db, user, account):
    """GET lists both directions; the stop route refuses a stranger's sent mail."""
    _stored(db, account, "<a@x>", needs_reply=True)
    sent.record(db, account, _item("<q@me>"))
    stranger = models.User(username="other", hashed_password="x")
    db.add(stranger)
    db.commit()
    foreign = sent.record(db, _mailbox(db, stranger), _item("<theirs@x>"))

    body = client.get("/api/emails/waiting").json()

    assert [mail["message_id"] for mail in body["for_me"]] == ["<a@x>"]
    assert body["for_me"][0]["conversation_key"] == "a@x"
    assert [(mail["subject"], mail["recipients"]) for mail in body["for_them"]] == [("Lunch", "ann@example.org")]
    assert client.delete(f"/api/emails/sent/{foreign.id}/waiting").status_code == 404
    assert client.delete(f"/api/emails/sent/{body['for_them'][0]['id']}/waiting").status_code == 204
    assert client.get("/api/emails/waiting").json()["for_them"] == []


def test_the_sent_folder_is_found_by_its_flag_or_its_usual_name():
    """The server's own marking wins; a German mailbox without it is still found."""
    flagged = [((b"\\HasNoChildren",), b"/", "INBOX"), ((b"\\Sent",), b"/", "[Gmail]/Gesendet")]
    named = [((), b".", "INBOX"), ((), b".", "INBOX.Gesendete Elemente"), ((), b".", "INBOX.Drafts")]

    assert imap_sent.sent_folder(flagged) == "[Gmail]/Gesendet"
    assert imap_sent.sent_folder(named) == "INBOX.Gesendete Elemente"
    assert imap_sent.sent_folder([((), b"/", "INBOX")]) is None


def test_an_imap_sent_message_is_read_with_its_thread(account):
    """Headers, recipients, the text and the time of a message of the Sent folder."""
    message = EmailMessage()
    message["Message-ID"] = "<r@me>"
    message["To"] = "Ann <ann@example.org>"
    message["Cc"] = "bob@example.org"
    message["Subject"] = "Re: Lunch"
    message["Date"] = "Mon, 04 Jan 2027 10:00:00 +0100"
    message["In-Reply-To"] = "<a@x>"
    message.set_content("Does Tuesday work?")

    item = imap_sent.item(message.as_bytes(), None, imap_sent.imap_service.IMAPMonitor(account))

    assert (item.message_id, item.subject, item.recipients) == (
        "<r@me>",
        "Re: Lunch",
        ("ann@example.org", "bob@example.org"),
    )
    assert item.sent_at.isoformat() == "2027-01-04T10:00:00+01:00"
    assert item.headers == {"In-Reply-To": "<a@x>"} and item.body.strip() == "Does Tuesday work?"
    assert imap_sent.item(b"Subject: no id\r\n\r\nText", None, imap_sent.imap_service.IMAPMonitor(account)) is None


def test_a_known_sent_mail_is_not_downloaded_again(account, monkeypatch):
    """Only the ids are read first; the text of a mail that is stored already stays on the server."""
    new = EmailMessage()
    new["Message-ID"] = "<new@me>"
    new["Date"] = "Mon, 04 Jan 2027 10:00:00 +0000"
    new.set_content("Any news?")
    asked = []

    class _Server:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def list_folders(self):
            return [((b"\\Sent",), b"/", "Sent")]

        def select_folder(self, name, readonly=False):
            asked.append((name, readonly))

        def search(self, criteria):
            return [2, 1]

        def fetch(self, uids, parts):
            asked.append((list(uids), parts))
            if parts == [imap_sent._ID_ONLY]:
                return {
                    uid: {imap_sent._ID_ANSWER: b"Message-ID: <%s@me>\r\n\r\n" % name}
                    for uid, name in ((1, b"old"), (2, b"new"))
                }
            return {2: {b"BODY[]": new.as_bytes()}}

    monkeypatch.setattr(imap_sent, "IMAPClient", _Server)
    monkeypatch.setattr(imap_sent.imap_service, "log_in", lambda client, account: None)

    (item,) = imap_sent.fetch_sent(account, utcnow(), frozenset({"<old@me>"}))

    assert item.message_id == "<new@me>" and conversations.asks(item.body)
    assert asked == [("Sent", True), ([1, 2], [imap_sent._ID_ONLY]), ([2], [b"BODY.PEEK[]", b"INTERNALDATE"])]


def test_outlook_mail_carries_the_conversation_outlook_names(account):
    """Inbox mail and Sent Items of one Outlook conversation share a key."""

    class _Graph:
        def list_inbox_since(self, since, **_):
            return [
                {
                    "id": "g1", "internetMessageId": "<a@x>", "conversationId": "AAQk=", "subject": "Lunch",
                    "from": {"emailAddress": {"address": "ann@example.org"}},
                    "receivedDateTime": "2027-01-04T09:00:00Z",
                }
            ]  # fmt: skip

        def list_sent_since(self, since, **_):
            return [
                {
                    "internetMessageId": "<r@me>", "conversationId": "AAQk=", "subject": "Re: Lunch",
                    "sentDateTime": "2027-01-04T10:00:00Z", "body": {"content": "Does Tuesday work?"},
                    "toRecipients": [{"emailAddress": {"address": "ann@example.org"}}],
                },
                {"subject": "no id", "sentDateTime": "2027-01-04T10:00:00Z"},
            ]  # fmt: skip

        def close(self):
            pass

    monitor = GraphMailMonitor(account, client_factory=_Graph)
    account.sync_cursor = "2027-01-01T00:00:00+00:00"
    (mail,) = monitor.fetch_new()
    (item,) = monitor.fetch_sent(utcnow())

    assert conversations.key(mail.message_id, mail.headers, mail.provider_conversation) == "graph:AAQk="
    assert conversations.key(item.message_id, item.headers, item.provider_conversation) == "graph:AAQk="
    assert item.sent_at.isoformat() == "2027-01-04T10:00:00+00:00" and item.recipients == ("ann@example.org",)


def test_the_reader_reads_when_due_and_survives_an_unreachable_mailbox(db, account, monkeypatch):
    """One reading per interval, from a day before the newest known mail; a refused login is logged, not raised."""
    monkeypatch.setattr(sent.database, "SessionLocal", lambda: db)
    monkeypatch.setattr(db, "close", lambda: None)
    asked = []
    reader = sent.SentFolderReader()

    assert reader.read_when_due(account, lambda since, known: asked.append(since) or [_item("<q@me>", days_ago=3)]) == 1
    assert reader.read_when_due(account, lambda since, known: pytest.fail("not due yet")) == 0
    assert utcnow() - asked[0] > timedelta(days=29)

    def refused(since, known):
        asked.append(known)
        asked.append(since)
        raise OSError("connection refused")

    assert sent.SentFolderReader().read_when_due(account, refused) == 0
    assert asked[1] == {"<q@me>"}
    assert timedelta(days=3, hours=23) < utcnow() - asked[2] < timedelta(days=4, hours=1)


def test_a_mail_janus_sends_is_known_as_sent_at_once(db, user, account, monkeypatch):
    """The reply settles its mail, carries a Message-ID, and its question is what the user waits for later."""
    original = _stored(db, account, "<a@x>", needs_reply=True)
    left = []
    monkeypatch.setattr(
        EmailSender, "_send_over_smtp", lambda self, account, message, recipients: left.append(message) or {}
    )

    EmailSender(db).send(
        user_id=user.id,
        to=["ann@example.org"],
        subject="Re: Lunch",
        body="Does Tuesday work?",
        reply_to_email_id=original.id,
    )

    (row,) = db.query(models.SentMail).all()
    assert row.message_id == left[0]["Message-ID"] and row.message_id.endswith("@example.com>")
    assert (row.conversation_key, row.asks, row.recipients) == ("a@x", True, "ann@example.org")
    assert row.sent_at.tzinfo is None and utcnow().replace(tzinfo=None) - row.sent_at < timedelta(minutes=1)
    assert not original.needs_reply


def test_removing_a_mailbox_removes_its_sent_mail(db, user, account, monkeypatch):
    """No sent mail is left behind without a mailbox."""
    monkeypatch.setattr("janus.workers.email.stop_mailbox_worker", lambda account_id, address: None)
    sent.record(db, account, _item("<q@me>"))

    assert mailbox_service.delete_account_for_user(db, account.id, user.id)
    assert db.query(models.SentMail).count() == 0


def test_a_reply_to_a_later_mail_stays_in_the_conversation(db, user, account, monkeypatch):
    """Answering the second mail of a thread files the reply under the thread's first mail and names it first."""
    original = _stored(db, account, "<b@x>", conversation_key="a@x")
    left = []
    monkeypatch.setattr(
        EmailSender, "_send_over_smtp", lambda self, account, message, recipients: left.append(message) or {}
    )

    EmailSender(db).send(
        user_id=user.id, to=["ann@example.org"], subject="Re: Lunch", body="Tuesday?", reply_to_email_id=original.id
    )

    assert db.query(models.SentMail).one().conversation_key == "a@x"
    assert (left[0]["In-Reply-To"], left[0]["References"]) == ("<b@x>", "<a@x> <b@x>")


def test_a_mail_answered_before_it_was_filed_needs_no_answer(db, user, account):
    """The Sent folder can be read before a new mail is marked: the stored answer counts then too."""
    from janus.agent_toolboxes.mail_processing import build_mail_processing_tools  # noqa: PLC0415
    from janus.agent_toolboxes.shared import ToolContext  # noqa: PLC0415

    answered = _stored(db, account, "<a@x>", hours_ago=5)
    open_mail = _stored(db, account, "<c@x>", hours_ago=5)
    sent.record(db, account, _item("<r@me>", days_ago=0.1, headers={"In-Reply-To": "<a@x>"}))
    tools = {
        tool.name: tool
        for tool in build_mail_processing_tools(ToolContext(db=db, user=user, connected_capabilities=frozenset()))
    }

    for mail in (answered, open_mail):
        tools["set_email_priority"].invoke(
            {"email_id": mail.id, "priority": "important", "reasoning": "Ann asks.", "needs_reply": True}
        )

    assert (answered.needs_reply, open_mail.needs_reply) == (False, True)
