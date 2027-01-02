"""The mail the user sent: kept to know which conversations are answered and where the user waits.

A sent mail is recorded when Janus sends it and when the mailbox monitors read the Sent folder, so that an answer
written in any mail program counts. Recording one settles the stored mail it answers (``needs_reply``); a sent mail
that asks something and got no answer is what the user waits for.
"""

from __future__ import annotations

import imaplib
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, exists, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from janus import database, event_logger, models
from janus.connectors.microsoft_graph import GraphError
from janus.mail import conversations, promises
from janus.services import planner_suggestion_review
from janus.services.oauth_connection_service import ConnectionUnusableError
from janus.time_utils import normalize_timestamp, utcnow

FIRST_LOOK_BACK = timedelta(days=30)
OVERLAP = timedelta(days=1)
#: An answer is not missed before this much time has passed, and not expected any more after the second span.
QUIET_FOR = timedelta(days=2)
GIVEN_UP_AFTER = timedelta(days=30)
MAX_WAITING = 10
READ_EVERY_SECONDS = 900.0
# What a mailbox that cannot be reached raises; reading the Sent folder must never stop the inbox monitor.
_UNREACHABLE = (imaplib.IMAP4.error, OSError, GraphError, ConnectionUnusableError)


@dataclass(frozen=True, slots=True)
class SentItem:
    """One message of a Sent folder."""

    message_id: str
    sent_at: datetime
    subject: str = ""
    body: str = ""
    recipients: tuple[str, ...] = ()
    headers: Mapping[str, str] = field(default_factory=dict)
    provider_conversation: str | None = None
    #: The conversation when the sender knows it (a reply to a stored mail); else it is read from the headers.
    conversation: str | None = None


def read_since(db: Session, account: models.EmailAccount) -> datetime:
    """From when the Sent folder is read: a day before the newest known mail, a month back the first time."""
    newest = db.scalar(
        select(models.SentMail.sent_at)
        .where(models.SentMail.account_id == account.id)
        .order_by(models.SentMail.sent_at.desc())
        .limit(1)
    )
    known = normalize_timestamp(newest)
    return (known - OVERLAP) if known is not None else utcnow() - FIRST_LOOK_BACK


def known_since(db: Session, account: models.EmailAccount, since: datetime) -> frozenset[str]:
    """The message ids of the mailbox's sent mail stored from ``since`` on."""
    ids = db.scalars(
        select(models.SentMail.message_id).where(
            models.SentMail.account_id == account.id, models.SentMail.sent_at >= since
        )
    )
    return frozenset(ids)


def _answered(
    db: Session, account: models.EmailAccount, item: SentItem, conversation: str | None, sent_at: datetime
) -> None:
    """Take the mail this one answers off the list of mail that needs an answer."""
    mailboxes = select(models.EmailAccount.id).where(models.EmailAccount.user_id == account.user_id)
    same_thread: list[ColumnElement[bool]] = [
        models.EmailRecord.message_id.in_(conversations.referenced(item.headers) or [""])
    ]
    if conversation is not None:
        same_thread.append(models.EmailRecord.conversation_key == conversation)
    waiting = (
        db.query(models.EmailRecord)
        .filter(
            models.EmailRecord.account_id.in_(mailboxes),
            models.EmailRecord.needs_reply.is_(True),
            models.EmailRecord.received_at <= sent_at,
            or_(*same_thread),
        )
        .all()
    )
    for mail in waiting:
        mail.needs_reply = False


def answered_since(db: Session, mail: models.EmailRecord) -> bool:
    """Whether a sent mail is stored that answers ``mail``: same conversation, same user, sent after it arrived.

    A reply can be read from the Sent folder before the incoming mail is marked as needing an answer.
    """
    if not mail.conversation_key or mail.received_at is None:
        return False
    account = db.get(models.EmailAccount, mail.account_id) if mail.account_id is not None else None
    if account is None:
        return False
    received = mail.received_at
    arrived = received.astimezone(UTC).replace(tzinfo=None) if received.tzinfo else received
    mailboxes = select(models.EmailAccount.id).where(models.EmailAccount.user_id == account.user_id)
    found = db.scalar(
        select(models.SentMail.id)
        .where(
            models.SentMail.account_id.in_(mailboxes),
            models.SentMail.conversation_key == mail.conversation_key,
            models.SentMail.sent_at >= arrived,
        )
        .limit(1)
    )
    return found is not None


def record(db: Session, account: models.EmailAccount, item: SentItem) -> models.SentMail | None:
    """Store one sent mail and settle what it answers; ``None`` when it is known already."""
    known = db.scalar(
        select(models.SentMail.id).where(
            models.SentMail.account_id == account.id, models.SentMail.message_id == item.message_id
        )
    )
    if known is not None:
        return None
    conversation = item.conversation or conversations.key(item.message_id, item.headers, item.provider_conversation)
    # Stored times are UTC without a zone; a zone left on the value would be dropped, not converted.
    sent_at = item.sent_at.astimezone(UTC).replace(tzinfo=None) if item.sent_at.tzinfo else item.sent_at
    row = models.SentMail(
        account_id=account.id,
        message_id=item.message_id,
        conversation_key=conversation,
        recipients=", ".join(item.recipients),
        subject=item.subject,
        snippet=conversations.own_text(item.body)[: conversations.OWN_TEXT_LENGTH],
        sent_at=sent_at,
        asks=conversations.asks(item.body),
    )
    db.add(row)
    _answered(db, account, item, conversation, sent_at)
    try:
        db.commit()
    except IntegrityError:  # another thread stored the same mail first
        db.rollback()
        return None
    _suggest_promised_task(db, account, row, item.body)
    return row


def _suggest_promised_task(db: Session, account: models.EmailAccount, row: models.SentMail, body: str) -> None:
    """Offer a task for a promise with a day in the user's own text, unless that day has passed."""
    promise = promises.find(conversations.own_text(body), row.sent_at.date())
    if promise is None or promise.due < utcnow().date():
        return
    to = row.recipients.split(",")[0].strip()
    planner_suggestion_review.record_suggestion(
        db,
        account.user_id,
        {
            "suggestion_type": models.PlannerSuggestionType.TASK.value,
            "title": promise.text,
            # Noon, so the day stays the same in every time zone the user may read it in.
            "due_at": datetime.combine(promise.due, datetime.min.time()).replace(hour=12),
            "reason": f"You promised this{f' to {to}' if to else ''} in a mail of {row.sent_at:%b %d}",
            "dedupe_key": f"promise:{row.message_id}",
        },
        source=models.PlannerItemSource.EMAIL_AGENT,
    )


def record_all(db: Session, account: models.EmailAccount, items: Iterable[SentItem]) -> int:
    """Store what is new of a Sent folder reading; returns how many mails were new."""
    return sum(record(db, account, item) is not None for item in items)


class SentFolderReader:
    """Reads one mailbox's Sent folder every ``READ_EVERY_SECONDS`` from its monitor thread."""

    def __init__(self) -> None:
        """Start due, so the first pass of a monitor reads the folder."""
        self._next = 0.0

    def read_when_due(
        self, account: models.EmailAccount, fetch: Callable[[datetime, frozenset[str]], list[SentItem]]
    ) -> int:
        """Read and record the folder when it is time; returns how many mails were new.

        ``fetch`` gets the time to read from and the message ids known since then, which it need not load again.
        """
        if time.monotonic() < self._next:
            return 0
        self._next = time.monotonic() + READ_EVERY_SECONDS
        db = database.SessionLocal()
        try:
            stored = db.get(models.EmailAccount, account.id)
            if stored is None:
                return 0
            since = read_since(db, stored)
            return record_all(db, stored, fetch(since, known_since(db, stored, since)))
        except _UNREACHABLE as exc:
            event_logger.log(
                models.EventType.WARNING,
                "SentFolderReader",
                f"Could not read the Sent folder of {account.email}: {type(exc).__name__}",
                user_id=account.user_id,
            )
            return 0
        finally:
            db.close()


def waiting_for_them(db: Session, user_id: int, *, now: datetime | None = None) -> list[models.SentMail]:
    """Sent mail that asks something and is the last word of its conversation for two days to a month."""
    now = now or utcnow()
    mailboxes = select(models.EmailAccount.id).where(models.EmailAccount.user_id == user_id)
    later = aliased(models.SentMail)
    answered = exists().where(
        models.EmailRecord.account_id.in_(mailboxes),
        models.EmailRecord.conversation_key == models.SentMail.conversation_key,
        models.EmailRecord.received_at > models.SentMail.sent_at,
    )
    followed_up = exists().where(
        later.account_id.in_(mailboxes),
        later.conversation_key == models.SentMail.conversation_key,
        later.sent_at > models.SentMail.sent_at,
    )
    return (
        db.query(models.SentMail)
        .filter(
            models.SentMail.account_id.in_(mailboxes),
            models.SentMail.asks.is_(True),
            models.SentMail.settled.is_(False),
            models.SentMail.conversation_key.is_not(None),
            models.SentMail.sent_at <= now - QUIET_FOR,
            models.SentMail.sent_at >= now - GIVEN_UP_AFTER,
            ~answered,
            ~followed_up,
        )
        .order_by(models.SentMail.sent_at.desc())
        .limit(MAX_WAITING)
        .all()
    )


def settle(db: Session, user_id: int, sent_id: int) -> bool:
    """Stop waiting for an answer to one sent mail; ``False`` when the user has no such mail."""
    row = (
        db.query(models.SentMail)
        .join(models.EmailAccount, models.SentMail.account_id == models.EmailAccount.id)
        .filter(models.SentMail.id == sent_id, models.EmailAccount.user_id == user_id)
        .first()
    )
    if row is None:
        return False
    row.settled = True
    db.commit()
    return True


def forget_mailbox(db: Session, account_id: int) -> None:
    """Drop the sent mail of a mailbox that is being removed; the caller commits."""
    db.query(models.SentMail).filter(models.SentMail.account_id == account_id).delete()


__all__ = [
    "SentFolderReader",
    "SentItem",
    "forget_mailbox",
    "known_since",
    "read_since",
    "record",
    "record_all",
    "settle",
    "waiting_for_them",
]
