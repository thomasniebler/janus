"""The questions coaches wait on, for the places outside the Coaches page that show them (the action inbox)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from janus import models
from janus.coaches import definitions as coach_definitions
from janus.coaches import rhythm as coach_rhythm
from janus.coaches import service as coach_service


def waiting(db: Session, user_id: int) -> list[tuple[models.Coach, models.CoachCheckin, str]]:
    """The open question of each active coach, with its title."""
    found = []
    for coach in coach_service.list_coaches(db, user_id):
        if coach.status != coach_service.ACTIVE:
            continue
        row = coach_rhythm.open_question(db, coach)
        if row is not None:
            title = coach_definitions.of(coach).title(row.kind, measured=row.watch_amount is not None)
            found.append((coach, row, title))
    return found


def dismiss(db: Session, user_id: int, checkin_id: int) -> bool:
    """Skip one of the owner's open questions; whether there was one."""
    for coach, row, _title in waiting(db, user_id):
        if row.id == checkin_id:
            coach_rhythm.skip(db, coach, row)
            return True
    return False
