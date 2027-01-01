"""Reply drafts in the mailbox's own Drafts folder (#227)."""

import email

import pytest

from janus import models
from janus.agent_toolboxes.mail import build_mail_tools
from janus.agent_toolboxes.shared import ToolContext
from janus.agent_tools import DEFAULT_TOOL_REGISTRY
from janus.mail import imap_drafts
from janus.services.email_sender import EmailSender


@pytest.fixture
def user(db):
    """A user with one password mailbox and a stored mail."""
    row = models.User(username="drafter", hashed_password="x")
    db.add(row)
    db.commit()
    mailbox = models.EmailAccount(
        name="drafter",
        email="me@example.com",
        password="x",
        user_id=row.id,
        imap_server="imap.example.com",
        is_active=True,
    )
    db.add(mailbox)
    db.commit()
    db.add(models.EmailRecord(account_id=mailbox.id, message_id="<a@x>", sender="ann@example.org", subject="Lunch"))
    db.commit()
    return row


@pytest.fixture
def appended(monkeypatch):
    """What was put into a Drafts folder: (mailbox address, parsed message)."""
    drafts = []

    def append(account, message):
        drafts.append((account.email, email.message_from_bytes(message)))
        return "Drafts"

    monkeypatch.setattr(imap_drafts, "append", append)
    monkeypatch.setattr(EmailSender, "_send_over_smtp", lambda *a, **k: pytest.fail("a draft is never sent"))
    return drafts


def test_the_drafts_folder_is_found_by_its_flag_or_its_usual_name():
    """The server's own marking wins; a German mailbox without it is still found."""
    flagged = [((b"\\HasNoChildren",), b"/", "INBOX"), ((b"\\Drafts",), b"/", "[Gmail]/Entwürfe")]
    named = [((), b".", "INBOX"), ((), b".", "INBOX.Entwürfe"), ((), b".", "INBOX.Sent")]

    assert imap_drafts.drafts_folder(flagged) == "[Gmail]/Entwürfe"
    assert imap_drafts.drafts_folder(named) == "INBOX.Entwürfe"
    assert imap_drafts.drafts_folder([((), b"/", "INBOX")]) is None


def test_a_draft_is_appended_with_the_draft_flag_and_never_to_the_inbox(user, db, monkeypatch):
    """The message goes into the Drafts folder over its own connection; without such a folder nothing is written."""
    calls = []

    class _Server:
        folders = [((b"\\Drafts",), b"/", "Drafts")]

        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def list_folders(self):
            return self.folders

        def append(self, folder, message, flags=()):
            calls.append((folder, message, list(flags)))

    monkeypatch.setattr(imap_drafts, "IMAPClient", _Server)
    monkeypatch.setattr(imap_drafts.imap_service, "log_in", lambda client, account: None)
    account = db.query(models.EmailAccount).one()

    assert imap_drafts.append(account, b"Subject: x\r\n\r\nText") == "Drafts"
    assert calls == [("Drafts", b"Subject: x\r\n\r\nText", [b"\\Draft"])]

    _Server.folders = [((), b"/", "INBOX")]
    with pytest.raises(imap_drafts.NoDraftsFolder, match="me@example.com has no Drafts folder"):
        imap_drafts.append(account, b"x")
    assert len(calls) == 1


def test_a_reply_draft_stays_in_its_conversation_and_nothing_is_sent(user, db, appended):
    """The draft answers the stored mail from the mailbox it arrived on and carries what a mail program needs."""
    stored = db.query(models.EmailRecord).one()
    tools = {tool.name: tool for tool in build_mail_tools(ToolContext(db=db, user=user))}

    result = tools["save_email_draft"].invoke(
        {"to": ["ann@example.org"], "subject": "Re: Lunch", "body": "Tuesday works.", "reply_to_email_id": stored.id}
    )

    ((address, message),) = appended
    assert address == "me@example.com"
    assert (message["To"], message["Subject"], message["In-Reply-To"]) == ("ann@example.org", "Re: Lunch", "<a@x>")
    assert message["Message-ID"].endswith("@example.com>") and message["Date"] and message["Bcc"] is None
    assert message.get_payload().strip() == "Tuesday works."
    assert result["status"] == "draft_saved" and result["folder"] == "Drafts" and result["in_thread"] is True
    assert db.query(models.SentMail).count() == 0, "a draft is not a sent mail"


def test_what_cannot_be_drafted_is_said_plainly(user, db, appended, monkeypatch):
    """An Outlook mailbox, another user's mail, an unreachable mailbox and an empty draft are refused with a reason."""
    tools = {tool.name: tool for tool in build_mail_tools(ToolContext(db=db, user=user))}
    draft = {"to": ["ann@example.org"], "subject": "Hi", "body": "Text"}
    stranger = models.User(username="stranger", hashed_password="x")
    db.add(stranger)
    db.commit()

    with pytest.raises(ValueError, match="body must not be blank"):
        tools["save_email_draft"].invoke(draft | {"body": "  "})
    with pytest.raises(ValueError, match="not found"):
        foreign = {tool.name: tool for tool in build_mail_tools(ToolContext(db=db, user=stranger))}
        foreign["save_email_draft"].invoke(draft | {"reply_to_email_id": db.query(models.EmailRecord).one().id})

    def unreachable(account, message):
        raise OSError("connection refused")

    monkeypatch.setattr(imap_drafts, "append", unreachable)
    with pytest.raises(ValueError, match="could not be saved in me@example.com"):
        tools["save_email_draft"].invoke(draft)

    db.query(models.EmailAccount).one().auth_type = "microsoft"
    db.commit()
    with pytest.raises(ValueError, match="cannot put drafts into an Outlook mailbox"):
        tools["save_email_draft"].invoke(draft)
    assert appended == []


def test_saving_a_draft_needs_the_same_approval_as_sending():
    """The tool lives in the send-mail toolbox, so every call is approved and unattended runs do not get it."""
    entry = next(entry for entry in DEFAULT_TOOL_REGISTRY.entries() if entry.id == "mail.send")

    assert entry.confirmation == "required"
    assert "Drafts" in entry.description
