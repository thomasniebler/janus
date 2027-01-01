"""What a user's devices are notified about besides the action inbox, and their quiet hours."""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from janus import models
from janus.schemas import push as push_schemas
from janus.services.coach_setup import owner_timezone

#: The occasions a user can switch; the action inbox is always announced.
OCCASIONS = ("replies", "questions", "tasks", "mail")


def get(db: Session, user_id: int) -> models.PushPreferences:
    """The user's preferences, created with the defaults on first use (no commit)."""
    row = db.query(models.PushPreferences).filter(models.PushPreferences.user_id == user_id).first()
    if row is None:
        row = models.PushPreferences(user_id=user_id)
        db.add(row)
        db.flush()
    return row


def enabled_occasions(preferences: models.PushPreferences) -> set[str]:
    """The occasions the user wants to hear about."""
    return {"inbox", *(name for name in OCCASIONS if getattr(preferences, name))}


def is_quiet(db: Session, preferences: models.PushPreferences, now: datetime) -> bool:
    """Whether ``now`` (naive UTC) lies in the user's quiet hours."""
    start, end = preferences.quiet_start_hour, preferences.quiet_end_hour
    if start == end:
        return False
    hour = now.replace(tzinfo=UTC).astimezone(ZoneInfo(owner_timezone(db, preferences.user_id))).hour
    return start <= hour < end if start < end else hour >= start or hour < end


def info(db: Session, user_id: int) -> push_schemas.PushPreferencesInfo:
    """The user's preferences with the clock their quiet hours run on (no commit)."""
    stored = push_schemas.PushPreferences.model_validate(get(db, user_id))
    return push_schemas.PushPreferencesInfo(**stored.model_dump(), timezone=owner_timezone(db, user_id))


def delete_all_for_user(db: Session, user_id: int) -> None:
    """Delete the user's preferences (no commit)."""
    db.query(models.PushPreferences).filter(models.PushPreferences.user_id == user_id).delete(synchronize_session=False)


__all__ = ["OCCASIONS", "delete_all_for_user", "enabled_occasions", "get", "info", "is_quiet"]
