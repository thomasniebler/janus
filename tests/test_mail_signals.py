"""What a mail tells without a model, and what the processor does with it."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from janus import database, models
from janus.mail import processor, signals
from janus.mail.incoming_mail import IncomingMail
from janus.mail.signals import MailSignals

LIST = {"List-Id": "<news.example.com>", "List-Unsubscribe": "<mailto:off@example.com>"}


@pytest.fixture
def db():
    """An empty database."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    database.Base.metadata.create_all(bind=engine)
    session = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    yield session
    session.close()


@pytest.fixture
def account(db):
    """A user with one mailbox."""
    user = models.User(username="owner", hashed_password="hash", is_admin=True)
    db.add_all([user, models.Settings()])
    db.commit()
    mailbox = models.EmailAccount(name="Work", email="Me@Example.com", password="x", user_id=user.id)
    db.add(mailbox)
    db.commit()
    return mailbox


def _mail(account, **fields):
    return IncomingMail(
        **{"account_id": account.id, "sender": "a@example.com", "subject": "Hi", "body": "Text", "message_id": "<1@x>"}
        | fields
    )


def test_recipients_say_whether_the_mail_is_addressed_to_the_mailbox(db, account):
    """The mailbox's own address among To and Cc, whatever its case; unknown when no recipient is named."""
    assert signals.of(db, _mail(account, recipients=("me@example.com", "b@example.com")), account).addressed is True
    assert signals.of(db, _mail(account, recipients=("all@example.com",)), account).addressed is False
    assert signals.of(db, _mail(account), account).addressed is None


@pytest.mark.parametrize(
    ("headers", "recipients", "bulk"),
    [
        (LIST | {"Precedence": "bulk"}, ("me@example.com",), True),
        (LIST, ("all@example.com",), True),
        ({"Auto-Submitted": "auto-generated"}, ("all@example.com",), True),
        # A newsletter header alone does not decide a mail that is sent to the user.
        (LIST, ("me@example.com",), False),
        # A reply on a list is a conversation, not bulk.
        (LIST | {"Precedence": "list", "In-Reply-To": "<0@x>"}, ("me@example.com",), False),
        ({"Auto-Submitted": "no"}, ("all@example.com",), False),
        ({}, ("all@example.com",), False),
    ],
)
def test_bulk_mail_is_told_from_its_headers(db, account, headers, recipients, bulk):
    """Only a list or a machine, writing to many and answering nothing, counts as clear bulk mail."""
    assert signals.of(db, _mail(account, headers=headers, recipients=recipients), account).bulk is bulk


def test_an_automatic_reply_is_filed_without_the_model(db, account, model):
    """An out-of-office note answers a mail of the user, and still needs no one's attention."""
    mail = _mail(account, headers={"Auto-Submitted": "auto-replied; owner-email=x", "In-Reply-To": "<0@x>"})

    stored = processor.EmailProcessor(db).process_email(mail)

    assert model.asked == []
    assert (stored.priority, stored.reasoning) == (models.Priority.DIGEST, signals.AUTO_REPLY_REASON)


def test_earlier_mail_of_the_sender_is_counted_over_the_users_mailboxes_only(db, account):
    """How often the sender wrote before and how often it mattered; another user's mail is not counted."""
    other_user = models.User(username="other", hashed_password="hash")
    db.add(other_user)
    db.commit()
    second = models.EmailAccount(name="Home", email="home@example.com", password="x", user_id=account.user_id)
    foreign = models.EmailAccount(name="Theirs", email="they@example.com", password="x", user_id=other_user.id)
    db.add_all([second, foreign])
    db.commit()
    for mailbox, priority in [
        (account, models.Priority.IMPORTANT),
        (second, models.Priority.DIGEST),
        (foreign, models.Priority.IMPORTANT),
    ]:
        db.add(models.EmailRecord(account_id=mailbox.id, sender="a@example.com", subject="s", priority=priority))
    db.commit()

    found = signals.of(db, _mail(account), account)

    assert (found.sender_seen, found.sender_important) == (2, 1)
    assert "Earlier mail from this sender: 2, of which 1 were important." in found.lines()
    assert "First mail from this sender." in signals.of(db, _mail(account, sender="new@example.com"), account).lines()


def test_the_lines_for_the_classifier_name_only_what_is_known():
    """Nothing is claimed about recipients when the mail named none."""
    assert MailSignals().lines() == ["First mail from this sender."]
    assert MailSignals(addressed=True, recipient_count=3, mailing_list=True, is_reply=True, sender_seen=1).lines() == [
        "Addressed to: the user and 2 others",
        "Sent through a mailing list.",
        "It is a reply in an existing conversation.",
        "Earlier mail from this sender: 1, of which 0 were important.",
    ]


class _Model:
    def __init__(self):
        self.asked = []

    def read_email(self, email_data, context=None, *, system_prompt=None):
        self.asked.append(email_data)
        return {
            "priority": models.Priority.IMPORTANT,
            "reasoning": "Asks for an answer",
            "confidence": models.ConfidenceLevel.HIGH,
        }


@pytest.fixture
def model(monkeypatch):
    """A classifier that records what it is asked; the follow-up steps are off."""
    fake = _Model()
    monkeypatch.setattr(processor.EmailProcessor, "_get_llm", lambda self: fake)
    monkeypatch.setattr(processor.EmailProcessor, "_follow_up", lambda self, step, email, work: None)
    return fake


def test_bulk_mail_gets_no_extractor_calls_but_is_still_filed_under_topics_that_name_it(db, account, monkeypatch):
    """Reminders, topic extraction and planner suggestions are skipped; marker keywords still apply."""
    steps = []
    monkeypatch.setattr(processor.EmailProcessor, "_follow_up", lambda self, step, email, work: steps.append(step))
    monkeypatch.setattr(processor.EmailProcessor, "_get_llm", lambda self: pytest.fail("no model for bulk mail"))
    bulk = _mail(account, headers=LIST | {"Precedence": "bulk"})
    personal = _mail(account, message_id="<2@x>", recipients=("me@example.com",))
    monkeypatch.setattr(
        processor.EmailProcessor, "_evaluate_rules", lambda self, mail: None if mail is bulk else models.Priority.DIGEST
    )

    processor.EmailProcessor(db).process_email(bulk)
    assert steps == ["topics"]

    steps.clear()
    read = _Model()
    monkeypatch.setattr(processor.EmailProcessor, "_get_llm", lambda self: read)
    processor.EmailProcessor(db).process_email(personal)
    assert steps == ["reminders", "topics", "planner suggestions"]
    assert len(read.asked) == 1  # one call for a mail, whatever follows from it


def test_the_marker_step_files_bulk_mail_without_a_model(db, account, monkeypatch):
    """The topics step of bulk mail is the marker filing alone."""
    filed = []
    monkeypatch.setattr(
        processor.TopicService,
        "file_by_markers",
        lambda self, email, *, user_id: filed.append((email.subject, user_id)),
    )
    monkeypatch.setattr(
        processor.TopicService, "capture_email_topics", lambda *a, **k: pytest.fail("no extraction for bulk mail")
    )

    processor.EmailProcessor(db).process_email(_mail(account, headers=LIST | {"Precedence": "bulk"}))

    assert filed == [("Hi", account.user_id)]


def test_clear_bulk_mail_is_filed_without_asking_the_model(db, account, model):
    """A newsletter costs no classification call and is stored as digest mail with its reason."""
    mail = _mail(account, headers=LIST | {"Precedence": "bulk"}, recipients=("me@example.com",))

    stored = processor.EmailProcessor(db).process_email(mail)

    assert model.asked == []
    assert (stored.priority, stored.reasoning) == (models.Priority.DIGEST, signals.BULK_REASON)
    assert stored.classification_confidence == models.ConfidenceLevel.MEDIUM


def test_other_mail_goes_to_the_model_with_its_signals(db, account, model):
    """The classifier is told who the mail is addressed to and what is known of the sender."""
    stored = processor.EmailProcessor(db).process_email(_mail(account, recipients=("me@example.com",)))

    assert stored.priority == models.Priority.IMPORTANT
    assert model.asked[0]["signals"] == ["Addressed to: the user directly", "First mail from this sender."]


def test_a_user_rule_still_decides_before_any_signal(db, account, model):
    """A rule that marks a newsletter important wins over its bulk headers."""
    db.add(
        models.Rule(user_id=account.user_id, field="sender", pattern="a@example", priority=models.Priority.IMPORTANT)
    )
    db.commit()

    stored = processor.EmailProcessor(db).process_email(_mail(account, headers=LIST | {"Precedence": "bulk"}))

    assert (stored.priority, stored.reasoning) == (models.Priority.IMPORTANT, "Matched user rule")
    # The model reads it once, for reminders, topics and suggestions; its own priority does not count.
    assert len(model.asked) == 1 and model.asked[0]["signals"] == []
