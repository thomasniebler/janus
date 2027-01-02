"""Memory facts age: Janus asks whether an old fact it keeps using is still true.

A fact is **old** when the user has not written, edited or confirmed it for ``AFTER`` (for a fact they never
touched: since Janus learned it), and **often used** when Janus's memory tools returned it ``MIN_READS`` times or
more. The memory review marks such facts (``confirm_asked_at``); each then waits on the Memory page and under
"Waiting for you" until the user says it is still right, changes it or lets Janus forget it. Nothing happens to a
fact nobody answers about: it stays as it is, and it is not asked about a second time.

No model is called, and at most ``OPEN_AT_ONCE`` questions stand at a time.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from janus import models

AFTER = timedelta(days=180)
MIN_READS = 5
OPEN_AT_ONCE = 3

_ACTIVE = models.AgentMemoryStatus.ACTIVE


def asked(db: Session, user_id: int) -> list[models.AgentMemoryFact]:
    """The user's facts Janus asks about, the longest asked first."""
    fact = models.AgentMemoryFact
    return (
        db.query(fact)
        .filter(fact.user_id == user_id, fact.status == _ACTIVE, fact.confirm_asked_at.is_not(None))
        .order_by(fact.confirm_asked_at, fact.id)
        .all()
    )


def ask(db: Session, user_id: int, now: datetime) -> int:
    """Mark the most used old facts as asked about, up to ``OPEN_AT_ONCE`` open questions; no commit."""
    room = OPEN_AT_ONCE - len(asked(db, user_id))
    if room <= 0:
        return 0
    fact = models.AgentMemoryFact
    rows = (
        db.query(fact)
        .filter(
            fact.user_id == user_id,
            fact.status == _ACTIVE,
            fact.confirm_asked_at.is_(None),
            fact.access_count >= MIN_READS,
            func.coalesce(fact.user_confirmed_at, fact.created_at) < now - AFTER,
        )
        .order_by(fact.access_count.desc(), fact.id)
        .limit(room)
        .all()
    )
    for row in rows:
        row.confirm_asked_at = now
    db.flush()
    return len(rows)
