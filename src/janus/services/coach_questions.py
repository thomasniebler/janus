"""The questions coaches wait on, for the places outside the Coaches page that show them (the action inbox)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from janus import models
from janus.services import coach_rhythm, coach_service

_TITLES = {
    coach_rhythm.UNIT: "How did it go today?",
    coach_rhythm.HOLD: "Are the complaints gone?",
    coach_rhythm.WEEK: "How was your week?",
}


def waiting(db: Session, user_id: int) -> list[tuple[models.Coach, models.CoachCheckin, str]]:
    """The open question of each active coach, with its title."""
    found = []
    for coach in coach_service.list_coaches(db, user_id):
        if coach.status != coach_service.ACTIVE:
            continue
        row = coach_rhythm.open_question(db, coach)
        if row is not None:
            has_run = row.kind == coach_rhythm.UNIT and row.watch_amount is not None
            found.append((coach, row, "How did it feel?" if has_run else _TITLES[row.kind]))
    return found


def dismiss(db: Session, user_id: int, checkin_id: int) -> bool:
    """Skip one of the owner's open questions; whether there was one."""
    for coach, row, _title in waiting(db, user_id):
        if row.id == checkin_id:
            coach_rhythm.skip(db, coach, row)
            return True
    return False
