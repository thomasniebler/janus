"""The one gate in front of what Janus sends to the owner's devices and messengers.

Every channel asks :func:`verdict` before it sends and calls :func:`count` after: Web Push
(``push_subscription_service.py``), Telegram (``telegram_service.send_to_owner``, ``telegram_held.py``) and the
WhatsApp alert (``agent_toolboxes/whatsapp.py``). The gate knows the owner's quiet hours and the day's limit
(``push_preferences``), and how urgent each kind of message is (:data:`LEVELS`). What it holds back is kept by
:func:`hold` and opens a conversation, so it waits in "Waiting for you"; a channel that gathers what was held
(Telegram) sends it in one message once the gate lets it through.

See ``docs/docs/tech-spec/background-workers-runtime.md#notification-gate``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from janus import models
from janus.services import push_preferences
from janus.services.coach_setup import owner_timezone
from janus.services.conversation_service import ConversationService, JanusConversationError
from janus.time_utils import to_naive_utc, utcnow

Verdict = Literal["send", "quiet", "limit"]
SEND: Verdict = "send"
QUIET: Verdict = "quiet"
LIMIT: Verdict = "limit"

#: Goes out at any hour and past the day's limit.
URGENT = "urgent"
#: Waits for the end of the quiet hours, and for the next day once the limit is reached.
NORMAL = "normal"

#: How urgent each kind of message is. A sender names one of these kinds; an unknown kind is refused.
LEVELS: dict[str, str] = {
    # What waits in the app, announced to the owner's devices.
    "push": NORMAL,
    # An automation's own message to the owner.
    "alert": NORMAL,
    # What was held back, sent together.
    "gathered": NORMAL,
    # The alert of the urgent check that runs while the owner is away: it exists to interrupt.
    "urgent_alert": URGENT,
    # A conversation a run marked urgent.
    "conversation": URGENT,
    # The answer of a run the owner started with a message of their own.
    "answer": URGENT,
    # The owner pressed "Send a test".
    "test": URGENT,
}

_WATCH_BUILTIN = "builtin.vacation_watch"
_OWNER_MESSAGE_SOURCES = frozenset({"event:telegram.message_received"})
TITLE_CHARS = 80


def kind_of_run(db: Session, user_id: int, trigger_id: str | None) -> str:
    """The kind of a run's message to its owner: the urgent check's, an answer, or an automation's alert."""
    if trigger_id is None:
        return "alert"
    run = (
        db.query(models.RuntimeTrigger)
        .filter(models.RuntimeTrigger.trigger_id == trigger_id, models.RuntimeTrigger.user_id == user_id)
        .first()
    )
    if run is None:
        return "alert"
    if run.source in _OWNER_MESSAGE_SOURCES:
        return "answer"
    definition = db.get(models.TriggerDefinition, run.definition_id) if run.definition_id else None
    return "urgent_alert" if definition is not None and definition.builtin_key == _WATCH_BUILTIN else "alert"


def origin_of_run(db: Session, user_id: int, trigger_id: str | None) -> str:
    """What the owner calls the run that sends: its automation's name."""
    if trigger_id is None:
        return "Janus"
    name = (
        db.query(models.RuntimeTrigger.definition_name)
        .filter(models.RuntimeTrigger.trigger_id == trigger_id, models.RuntimeTrigger.user_id == user_id)
        .scalar()
    )
    return str(name or "Janus")


def _today(db: Session, user_id: int, now: datetime) -> object:
    """The day of ``now`` (naive UTC) on the owner's clock."""
    return now.replace(tzinfo=UTC).astimezone(ZoneInfo(owner_timezone(db, user_id))).date()


def _naive(now: datetime | None) -> datetime:
    moment = to_naive_utc(now or utcnow())
    assert moment is not None  # noqa: S101 - to_naive_utc returns None only for None
    return moment


def verdict(db: Session, user_id: int, kind: str, now: datetime | None = None) -> Verdict:
    """Whether a message of ``kind`` may go out now; otherwise why not."""
    level = LEVELS[kind]
    if level == URGENT:
        return SEND
    moment = _naive(now)
    preferences = push_preferences.get(db, user_id)
    if push_preferences.is_quiet(db, preferences, moment):
        return QUIET
    limit = preferences.daily_limit
    if limit and preferences.sent_day == _today(db, user_id, moment) and preferences.sent_count >= limit:
        return LIMIT
    return SEND


def left_today(db: Session, user_id: int, now: datetime | None = None) -> int | None:
    """How many more notifications fit into the owner's day; ``None`` without a limit."""
    moment = _naive(now)
    preferences = push_preferences.get(db, user_id)
    if not preferences.daily_limit:
        return None
    sent = preferences.sent_count if preferences.sent_day == _today(db, user_id, moment) else 0
    return max(0, preferences.daily_limit - sent)


def count(db: Session, user_id: int, amount: int = 1, now: datetime | None = None) -> None:
    """Add ``amount`` sent notifications to the owner's day (no commit)."""
    if amount <= 0:
        return
    moment = _naive(now)
    preferences = push_preferences.get(db, user_id)
    today = _today(db, user_id, moment)
    if preferences.sent_day != today:
        preferences.sent_day, preferences.sent_count = today, 0
    preferences.sent_count += amount
    db.flush()


def hold(  # noqa: PLR0913 - what a held message is
    db: Session,
    user_id: int,
    *,
    channel: str,
    kind: str,
    reason: Verdict,
    text: str,
    origin: str = "Janus",
    gathers: bool,
) -> models.HeldMessage:
    """Keep a message the gate held back and let it wait in "Waiting for you" (commits).

    ``gathers`` says whether the channel sends what was held later, in one message; where it does not, the
    conversation is all the owner gets.
    """
    now = _naive(None)
    held = models.HeldMessage(
        user_id=user_id,
        channel=channel,
        kind=kind,
        reason=reason,
        origin=origin[:200] or "Janus",
        text=text,
        released_at=None if gathers else now,
        created_at=now,
    )
    db.add(held)
    try:
        conversation = ConversationService(db).start_digest(user_id, title=_title(origin, text), message=text)
        db.flush()
        held.conversation_id = conversation.id
    except JanusConversationError:
        # Text a conversation may not carry (a link): it still goes out with the gathered message.
        held.conversation_id = None
    db.commit()
    return held


def _title(origin: str, text: str) -> str:
    first_line = " ".join(text.split())
    title = first_line if origin == "Janus" else f"{origin}: {first_line}"
    return title if len(title) <= TITLE_CHARS else title[: TITLE_CHARS - 1].rstrip() + "…"


def waiting(db: Session, channel: str) -> dict[int, list[models.HeldMessage]]:
    """The held messages of ``channel`` that have not gone out, oldest first, by owner."""
    rows = (
        db.query(models.HeldMessage)
        .filter(models.HeldMessage.channel == channel, models.HeldMessage.released_at.is_(None))
        .order_by(models.HeldMessage.created_at, models.HeldMessage.id)
        .all()
    )
    by_owner: dict[int, list[models.HeldMessage]] = {}
    for row in rows:
        by_owner.setdefault(row.user_id, []).append(row)
    return by_owner


def released(db: Session, rows: list[models.HeldMessage], now: datetime | None = None) -> None:
    """Mark held messages as gone out (no commit)."""
    moment = _naive(now)
    for row in rows:
        row.released_at = moment


def note(reason: Verdict) -> str:
    """What a run is told about a message that was held back."""
    why = "it is the owner's quiet time" if reason == QUIET else "the owner's notifications for today are used up"
    return f"Not sent now: {why}. The message waits for the owner in Janus and is not lost; do not send it again."


def delete_all_for_user(db: Session, user_id: int) -> None:
    """Delete the user's held messages (no commit)."""
    db.query(models.HeldMessage).filter(models.HeldMessage.user_id == user_id).delete(synchronize_session=False)


__all__ = [
    "LEVELS",
    "LIMIT",
    "NORMAL",
    "QUIET",
    "SEND",
    "URGENT",
    "Verdict",
    "count",
    "delete_all_for_user",
    "hold",
    "kind_of_run",
    "note",
    "origin_of_run",
    "released",
    "verdict",
    "waiting",
]
