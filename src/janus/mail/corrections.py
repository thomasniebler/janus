"""What the user's own corrections say about a new mail.

A correction sets ``EmailRecord.corrected_at``. The classifier gets the newest corrections as examples and, for the
sender of the new mail, how often the user put that sender's mail where. A sender the user keeps marking important
is not filed as bulk mail by the signals alone.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func
from sqlalchemy.orm import Session

from janus import models
from janus.mail.incoming_mail import IncomingMail
from janus.services import mail_prompt

EXAMPLES = 20
_SUBJECT_CHARS = 120


@dataclass(frozen=True, slots=True)
class Corrections:
    """The user's corrections that bear on one fetched mail."""

    #: How often the user marked mail of this sender important, and how often something else.
    sender_important: int = 0
    sender_other: int = 0
    #: The newest corrected mails of the user: sender, subject, and the label the user chose.
    examples: tuple[tuple[str, str, str], ...] = ()

    @property
    def wants_sender(self) -> bool:
        """The user marked this sender's mail important, and more often than anything else."""
        return self.sender_important > self.sender_other

    def lines(self) -> list[str]:
        """What is known about the sender, as lines beside the signals."""
        if not (self.sender_important or self.sender_other):
            return []
        return [
            f"The user corrected earlier mail from this sender: {self.sender_important} to important, "
            f"{self.sender_other} to something less."
        ]

    def examples_text(self) -> str:
        """The examples as untrusted blocks (subjects come from mail), or a line saying there are none."""
        if not self.examples:
            return "None yet."
        return "\n".join(
            mail_prompt.format_email_content(index, sender, subject, None, priority=label)
            for index, (sender, subject, label) in enumerate(self.examples, start=1)
        )


def of(db: Session, mail: IncomingMail, account: models.EmailAccount | None) -> Corrections:
    """The corrections of the owner of ``account`` that bear on ``mail``."""
    if account is None:
        return Corrections()
    record = models.EmailRecord
    mailboxes = db.query(models.EmailAccount.id).filter(models.EmailAccount.user_id == account.user_id)
    corrected = (record.account_id.in_(mailboxes), record.corrected_at.is_not(None))
    counts = dict(
        db.query(record.priority, func.count(record.id))
        .filter(*corrected, record.sender == mail.sender)
        .group_by(record.priority)
        .all()
        if mail.sender
        else []
    )
    important = counts.pop(models.Priority.IMPORTANT, 0)
    newest = db.query(record).filter(*corrected).order_by(record.corrected_at.desc(), record.id.desc()).limit(EXAMPLES)
    return Corrections(
        sender_important=important,
        sender_other=sum(counts.values()),
        examples=tuple(
            (
                row.sender or "",
                mail_prompt.truncate_text(row.subject, _SUBJECT_CHARS),
                (row.priority or models.Priority.DIGEST).value,
            )
            for row in newest
        ),
    )
