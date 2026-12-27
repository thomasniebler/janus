"""What the Secretary has to say but can wait: collected as notes, delivered as one conversation a day.

``start_conversation`` calls :func:`add` instead of opening a chat when the run belongs to the Secretary
(:func:`collects`) and the message is not urgent. The trigger scheduler calls :func:`deliver_due` on every tick;
it opens the day's conversation once the owner's clock passed ``secretary_notes_hour``.

See ``docs/docs/tech-spec/background-workers-runtime.md#janus-started-conversations``.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from janus import models
from janus.notifications import NotificationService
from janus.services import vacation_service
from janus.services.conversation_service import ConversationService, JanusConversationError
from janus.time_utils import utcnow

logger = logging.getLogger("janus")

#: When notes are delivered while the owner has not chosen an hour.
DEFAULT_NOTES_HOUR = 17
#: Notes one owner's runs may leave per rolling day.
MAX_NOTES_PER_DAY = 10
#: Follow-ups looked through to find the run a chain began with; chains are far shorter.
_MAX_CHAIN = 20
#: ``TriggerDefinition.builtin_key`` of the Secretary (``builtin_triggers`` imports this layer, not the reverse).
_SECRETARY_KEY = "builtin.secretary"


def collects(db: Session, trigger: models.RuntimeTrigger) -> bool:
    """Whether ``trigger`` is a Secretary run, or a follow-up one of them scheduled.

    Any other run opens its conversation at once: the user asked for that trigger, at that time.
    """
    current: models.RuntimeTrigger | None = trigger
    for _ in range(_MAX_CHAIN):
        if current is None:
            return False
        definition = db.get(models.TriggerDefinition, current.definition_id) if current.definition_id else None
        if definition is not None and definition.builtin_key == _SECRETARY_KEY:
            return True
        if current.parent_trigger_id is None:
            return False
        current = (
            db.query(models.RuntimeTrigger)
            .filter(
                models.RuntimeTrigger.trigger_id == current.parent_trigger_id,
                models.RuntimeTrigger.user_id == trigger.user_id,
            )
            .first()
        )
    return False


def add(
    db: Session, user_id: int, *, title: str, message: str, trigger_id: str, options: Sequence[str] = ()
) -> models.JanusNote:
    """Keep one note for the day's conversation, under the same content rules as a conversation of its own."""
    service = ConversationService(db)
    title, message, answers = service.check_janus_text(title, message, options)
    notes = db.query(models.JanusNote).filter(models.JanusNote.user_id == user_id)
    if notes.filter(models.JanusNote.trigger_id == trigger_id).count() or service.count_janus_conversations_of_run(
        user_id, trigger_id
    ):
        raise JanusConversationError("this run has already told the user something, the most one run may")
    if notes.filter(models.JanusNote.created_at >= utcnow() - timedelta(days=1)).count() >= MAX_NOTES_PER_DAY:
        raise JanusConversationError(
            f"there are already {MAX_NOTES_PER_DAY} notes from the last day, the most allowed; put this in the "
            "run's result instead"
        )
    note = models.JanusNote(user_id=user_id, title=title, message=message, options=answers, trigger_id=trigger_id)
    db.add(note)
    db.commit()
    return note


def owner_now(db: Session, user_id: int, now: datetime) -> datetime:
    """``now`` on the owner's clock: the Secretary's timezone, which follows the browser until it is edited."""
    timezone = (
        db.query(models.TriggerDefinition.timezone)
        .filter(
            models.TriggerDefinition.user_id == user_id,
            models.TriggerDefinition.builtin_key == _SECRETARY_KEY,
        )
        .scalar()
    )
    try:
        zone = ZoneInfo(timezone or "UTC")
    except Exception:  # noqa: BLE001 - an unknown zone must not hold the caller back
        zone = ZoneInfo("UTC")
    return now.astimezone(zone)


def _owner_clock(db: Session, user_id: int, now: datetime) -> tuple[datetime, int]:
    """``now`` on the owner's clock, and the hour notes are due."""
    hour = (
        db.query(models.NotificationPreference.secretary_notes_hour)
        .filter(models.NotificationPreference.user_id == user_id)
        .scalar()
    )
    return owner_now(db, user_id, now), DEFAULT_NOTES_HOUR if hour is None else hour


def _delivered_today(db: Session, user_id: int, local_now: datetime) -> bool:
    midnight = local_now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC).replace(tzinfo=None)
    return (
        db.query(models.JanusNote.id)
        .filter(models.JanusNote.user_id == user_id, models.JanusNote.delivered_at >= midnight)
        .first()
        is not None
    )


def _deliver(db: Session, user_id: int, local_now: datetime, delivered_at: datetime) -> str:
    notes = (
        db.query(models.JanusNote)
        .filter(models.JanusNote.user_id == user_id, models.JanusNote.delivered_at.is_(None))
        .order_by(models.JanusNote.created_at, models.JanusNote.id)
        .all()
    )
    if len(notes) == 1:
        title, message = str(notes[0].title), str(notes[0].message)
    else:
        title = f"{len(notes)} notes for {local_now.strftime('%A, %d %B')}"
        message = "\n\n".join(f"**{note.title}**\n\n{note.message}" for note in notes)
    conversation = ConversationService(db).start_digest(
        user_id, title=title, message=message, questions=[(str(note.title), note.options or ()) for note in notes]
    )
    for note in notes:
        note.conversation_id, note.delivered_at = conversation.id, delivered_at
    db.commit()
    return title


def deliver_due(db: Session, now: datetime | None = None) -> int:
    """Open the day's conversation for every owner whose notes are due; returns how many were opened."""
    now = now or datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    waiting = db.query(models.JanusNote.user_id).filter(models.JanusNote.delivered_at.is_(None)).distinct().all()
    opened = 0
    for (user_id,) in waiting:
        try:
            local_now, hour = _owner_clock(db, user_id, now)
            if local_now.hour < hour or _delivered_today(db, user_id, local_now):
                continue
            if vacation_service.is_away(db, user_id):
                continue  # they wait for the owner's return
            title = _deliver(db, user_id, local_now, now.astimezone(UTC).replace(tzinfo=None))
        except Exception:  # noqa: BLE001 - one owner's failure must not hold back the others; retried next tick
            db.rollback()
            logger.exception("Could not deliver the notes of user %s", user_id)
            continue
        NotificationService.notify_conversation(title)
        opened += 1
    return opened


def recent(db: Session, user_id: int, since: datetime, limit: int) -> list[models.JanusNote]:
    """The owner's newest notes written since ``since`` (naive UTC)."""
    return (
        db.query(models.JanusNote)
        .filter(models.JanusNote.user_id == user_id, models.JanusNote.created_at > since)
        .order_by(models.JanusNote.created_at.desc(), models.JanusNote.id.desc())
        .limit(limit)
        .all()
    )


def delete_all_for_user(db: Session, user_id: int) -> None:
    """Delete a user's notes: SQLite does not cascade, and a reused id must not inherit them."""
    db.query(models.JanusNote).filter(models.JanusNote.user_id == user_id).delete(synchronize_session=False)
