"""How well Janus sorts mail, read from the user's own corrections.

A correction keeps where Janus had put the mail (``EmailRecord.corrected_from``). With that:

- **shown as important** is mail Janus marked important: still important and never moved, or moved away from it.
- **wrongly shown** is mail the user moved away from important.
- **missed** is mail the user moved to important.

Mail the user never corrected counts as sorted right, so both shares are the best case: what the user did not
bother to correct is not seen. Corrections made before the first label was kept are left out.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from janus import models

_IMPORTANT = models.Priority.IMPORTANT


def _rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def summary(db: Session, user_id: int, start: datetime, end: datetime) -> dict[str, Any]:
    """The figures for the user's mail received in ``[start, end)`` (naive UTC)."""
    mail = models.EmailRecord
    rows = db.execute(
        select(mail.priority, mail.corrected_from).where(
            mail.account_id.in_(select(models.EmailAccount.id).where(models.EmailAccount.user_id == user_id)),
            mail.received_at >= start,
            mail.received_at < end,
        )
    )
    shown = wrongly_shown = missed = corrected = 0
    for priority, first in rows:
        moved = first is not None and first != priority
        corrected += 1 if moved else 0
        was_important = (first or priority) == _IMPORTANT
        shown += 1 if was_important else 0
        if moved and was_important:
            wrongly_shown += 1
        elif moved and priority == _IMPORTANT:
            missed += 1
    rightly_shown = shown - wrongly_shown
    return {
        "corrected": corrected,
        "shown_as_important": shown,
        "wrongly_shown": wrongly_shown,
        "missed": missed,
        # Of what Janus showed as important, the share the user left there.
        "shown_rightly_rate": _rate(rightly_shown, shown),
        # Of what turned out important, the share Janus had shown.
        "found_rate": _rate(rightly_shown, rightly_shown + missed),
    }
