"""What a fetched mail tells about itself without a model.

Who it is addressed to, whether a mailing list or a machine sent it, whether it answers something, and what earlier
mail from the same sender was worth. The processor files clear bulk mail from these alone and hands the rest, with
the signals, to the classifier.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func
from sqlalchemy.orm import Session

from janus import models
from janus.mail.incoming_mail import IncomingMail

_BULK_PRECEDENCE = frozenset({"bulk", "junk", "list"})
BULK_REASON = "Mailing list or automatic bulk mail, filed without a model."
AUTO_REPLY_REASON = "Automatic reply (out of office or similar), filed without a model."


@dataclass(frozen=True, slots=True)
class MailSignals:
    """The model-free facts about one fetched mail."""

    #: Whether the mailbox's own address is among To and Cc; ``None`` when the mail names no recipients.
    addressed: bool | None = None
    recipient_count: int = 0
    mailing_list: bool = False
    bulk_precedence: bool = False
    automatic: bool = False
    #: An automatic answer to a mail, such as an out-of-office note.
    auto_reply: bool = False
    is_reply: bool = False
    #: Earlier mail of this sender in the user's mailboxes, and how much of it was important.
    sender_seen: int = 0
    sender_important: int = 0

    @property
    def bulk(self) -> bool:
        """Clear bulk mail: a list or a machine sent it to many, and it answers nothing."""
        if self.is_reply or not (self.mailing_list or self.automatic):
            return False
        return self.bulk_precedence or self.addressed is False

    @property
    def digest_reason(self) -> str | None:
        """Why this mail is filed as digest without a model, or ``None`` when a model has to look."""
        if self.auto_reply:
            return AUTO_REPLY_REASON
        return BULK_REASON if self.bulk else None

    def lines(self) -> list[str]:
        """The signals as short lines for the classifier's prompt."""
        lines = []
        if self.addressed is not None:
            to_whom = (
                "the user directly" if self.recipient_count <= 1 else f"the user and {self.recipient_count - 1} others"
            )
            lines.append(
                f"Addressed to: {to_whom}" if self.addressed else "Addressed to: others, not the user's address"
            )
        if self.mailing_list:
            lines.append("Sent through a mailing list.")
        if self.automatic:
            lines.append("Sent automatically by a machine.")
        if self.is_reply:
            lines.append("It is a reply in an existing conversation.")
        if self.sender_seen:
            lines.append(
                f"Earlier mail from this sender: {self.sender_seen}, of which {self.sender_important} were important."
            )
        else:
            lines.append("First mail from this sender.")
        return lines


def of(db: Session, mail: IncomingMail, account: models.EmailAccount | None) -> MailSignals:
    """Read the signals of ``mail``, fetched from ``account``."""
    headers = {name.lower(): value.strip() for name, value in mail.headers.items()}
    own = (account.email or "").strip().lower() if account is not None else ""
    recipients = {address.strip().lower() for address in mail.recipients if address.strip()}
    auto_submitted = headers.get("auto-submitted", "no").lower().split(";")[0].strip()
    automatic = auto_submitted not in {"", "no"}
    seen, important = _sender_history(db, mail, account)
    return MailSignals(
        addressed=(own in recipients) if recipients and own else None,
        recipient_count=len(recipients),
        mailing_list="list-id" in headers or "list-unsubscribe" in headers,
        bulk_precedence=headers.get("precedence", "").lower() in _BULK_PRECEDENCE,
        automatic=automatic,
        auto_reply=auto_submitted == "auto-replied",
        is_reply="in-reply-to" in headers or "references" in headers,
        sender_seen=seen,
        sender_important=important,
    )


def _sender_history(db: Session, mail: IncomingMail, account: models.EmailAccount | None) -> tuple[int, int]:
    if account is None or not mail.sender:
        return 0, 0
    mailboxes = db.query(models.EmailAccount.id).filter(models.EmailAccount.user_id == account.user_id)
    rows = (
        db.query(models.EmailRecord.priority, func.count(models.EmailRecord.id))
        .filter(models.EmailRecord.account_id.in_(mailboxes), models.EmailRecord.sender == mail.sender)
        .group_by(models.EmailRecord.priority)
        .all()
    )
    counts = {priority: count for priority, count in rows}
    return sum(counts.values()), counts.get(models.Priority.IMPORTANT, 0)
