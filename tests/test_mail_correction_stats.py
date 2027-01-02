"""How well mail is sorted, read from the user's corrections (#159)."""

from datetime import UTC, datetime

import pytest

from janus import models
from janus.mail import correction_stats
from janus.services.email_service import EmailService
from janus.services.stats_service import StatsService

NOW = datetime(2026, 9, 10, 12, 0, tzinfo=UTC)
START, END = datetime(2026, 9, 1), datetime(2026, 9, 11)
_P = models.Priority


@pytest.fixture
def user(db):
    """A user with one mailbox."""
    user = models.User(username="ada", hashed_password="x", is_admin=False)
    db.add(user)
    db.commit()
    db.add(models.EmailAccount(user_id=user.id, name="acct-ada", email="ada@example.test"))
    db.commit()
    return user


def _mail(db, user, priority, *, first=None, day=9, sender="a@example.test"):
    account = db.query(models.EmailAccount).filter_by(user_id=user.id).one()
    count = db.query(models.EmailRecord).count()
    record = models.EmailRecord(
        account_id=account.id,
        message_id=f"m{count}",
        subject=f"Subject {count}",
        sender=sender,
        received_at=datetime(2026, 9, day, 8),
        priority=priority,
        corrected_from=first,
    )
    db.add(record)
    db.commit()
    return record


def test_the_shares_come_from_where_the_user_moved_mail(db, user):
    """Eight shown as important, two of them wrongly; one important mail was missed."""
    for _ in range(6):
        _mail(db, user, _P.IMPORTANT)
    _mail(db, user, _P.DIGEST, first=_P.IMPORTANT)
    _mail(db, user, _P.SPAM, first=_P.IMPORTANT)
    _mail(db, user, _P.IMPORTANT, first=_P.DIGEST)
    _mail(db, user, _P.IGNORE, first=_P.DIGEST)  # moved, but never about what is shown
    _mail(db, user, _P.DIGEST)

    assert correction_stats.summary(db, user.id, START, END) == {
        "corrected": 4,
        "shown_as_important": 8,
        "wrongly_shown": 2,
        "missed": 1,
        "shown_rightly_rate": 0.75,
        "found_rate": round(6 / 7, 4),
    }


def test_mail_moved_back_to_its_first_label_is_not_a_correction(db, user):
    """The user changed their mind: Janus was right after all."""
    _mail(db, user, _P.IMPORTANT, first=_P.IMPORTANT)

    figures = correction_stats.summary(db, user.id, START, END)

    assert (figures["corrected"], figures["wrongly_shown"], figures["shown_rightly_rate"]) == (0, 0, 1.0)


def test_without_mail_there_are_no_shares_and_other_users_and_days_stay_out(db, user):
    """Nothing to divide by gives no share, not a perfect one."""
    other = models.User(username="bob", hashed_password="x", is_admin=False)
    db.add(other)
    db.commit()
    db.add(models.EmailAccount(user_id=other.id, name="acct-bob", email="bob@example.test"))
    db.commit()
    _mail(db, other, _P.DIGEST, first=_P.IMPORTANT)
    _mail(db, user, _P.DIGEST, first=_P.IMPORTANT, day=20)

    assert correction_stats.summary(db, user.id, START, END) == {
        "corrected": 0,
        "shown_as_important": 0,
        "wrongly_shown": 0,
        "missed": 0,
        "shown_rightly_rate": None,
        "found_rate": None,
    }


def test_a_correction_keeps_the_first_label_through_a_second_one(db, user, monkeypatch):
    """What counts is where Janus put the mail, not where the user had it in between."""
    monkeypatch.setattr(EmailService, "_explain_importance", lambda *_: None)
    record = _mail(db, user, _P.IMPORTANT)
    service = EmailService(db)

    service.update_email_priority_for_user(record.id, _P.DIGEST, user)
    service.update_email_priority_for_user(record.id, _P.IGNORE, user)

    db.refresh(record)
    assert (record.priority, record.corrected_from) == (_P.IGNORE, _P.IMPORTANT)
    assert correction_stats.summary(db, user.id, START, END)["wrongly_shown"] == 1


def test_a_relabel_by_an_unattended_run_is_not_a_correction(db, user):
    """Only the user's own choice says Janus was wrong."""
    record = _mail(db, user, _P.DIGEST)

    EmailService(db).update_email_priority_for_user(record.id, _P.IGNORE, user, by_user=False)

    db.refresh(record)
    assert record.corrected_from is None


def test_the_stats_summary_carries_the_figures(db, user):
    """The Stats page reads them with the mail counts."""
    _mail(db, user, _P.IMPORTANT)
    _mail(db, user, _P.IMPORTANT, first=_P.DIGEST)

    mail = StatsService(db).summary(user.id, days=7, tz_name="UTC", now=NOW)["mail"]

    assert mail["corrections"]["missed"] == 1
    assert mail["corrections"]["found_rate"] == 0.5
