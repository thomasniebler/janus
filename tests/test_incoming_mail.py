"""The fetched-mail type: what identifies a mail, what rules may read, and how loose fields become one."""

from datetime import UTC, datetime

import pytest

from janus.mail.incoming_mail import IncomingMail, MailAttachment


def _mail(**fields):
    return IncomingMail(**{"account_id": 3, "sender": "a@example.com", "subject": "Hi", "body": "Text", **fields})


def test_a_mail_is_known_by_its_mailbox_and_message_id_or_uid():
    """The same Message-ID in two mailboxes is two mails; without one the UID identifies it."""
    assert _mail(message_id="<m@x>").stable_key == "3:<m@x>"
    assert _mail(message_id="<m@x>", account_id=4).stable_key == "4:<m@x>"
    assert _mail(uid=9).stable_key == "3:uid-9"


def test_the_snippet_is_the_start_of_the_text_or_of_the_providers_preview():
    """A mail without text falls back to the preview the provider sent."""
    assert _mail(body="  " + "x" * 150).snippet == "x" * 98
    assert _mail(body="", preview="Preview only").snippet == "Preview only"


@pytest.mark.parametrize(
    ("field", "expected"),
    [("sender", "a@example.com"), ("subject", "Hi"), ("body", "Text"), ("snippet", "Text"), ("attachments", "")],
)
def test_a_rule_reads_text_fields_only(field, expected):
    """A rule on a field that is not text (or does not exist) matches nothing."""
    mail = _mail(attachments=(MailAttachment(filename="a.txt", mime_type="text/plain", data=b"x"),))

    assert mail.rule_field(field) == expected
    assert mail.rule_field("account_id") == ""


def test_loose_fields_become_a_mail_and_an_unreadable_time_is_dropped():
    """A producer without a mailbox message hands over plain fields."""
    mail = IncomingMail.from_mapping(
        {
            "account_id": "3",
            "message_id": "<m@x>",
            "uid": 4,
            "subject": None,
            "snippet": "Short",
            "received_at": "2026-04-07T10:00:00Z",
            "attachments": [{"filename": "a.txt", "mime_type": "text/plain", "data": b"x"}],
        }
    )

    assert (mail.account_id, mail.uid, mail.subject, mail.sender, mail.snippet) == (3, 4, "", "", "Short")
    assert mail.received_at == datetime(2026, 4, 7, 10, 0, tzinfo=UTC)
    assert mail.attachments == (MailAttachment(filename="a.txt", mime_type="text/plain", data=b"x"),)
    assert IncomingMail.from_mapping({"account_id": 3, "received_at": "not-a-time"}).received_at is None


def test_the_summary_for_the_classifier_leaves_attachments_and_headers_out():
    """What goes to the model and the log is text only."""
    mail = _mail(headers={"List-Id": "x"}, attachments=(MailAttachment(filename=None, mime_type=None, data=b"x"),))

    assert set(mail.summary()) == {
        "message_id",
        "account_id",
        "uid",
        "sender",
        "subject",
        "snippet",
        "body",
        "received_at",
    }
