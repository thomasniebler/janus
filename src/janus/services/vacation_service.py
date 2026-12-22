"""Vacation mode: the owner's vacation periods, and what they change while one is active.

While a confirmed period is active, nothing interrupts the owner except urgent WhatsApp alerts from the
built-in **Vacation urgent check**. This module owns the periods and answers the two questions the rest of
Janus asks: *is this user away?* (:func:`is_away`) and *keep this alert for the digest* (:func:`hold_alert`).
Collecting Teams and calendar changes is in :mod:`janus.services.vacation_collect`, the digest and the urgent
check's input in :mod:`janus.services.vacation_digest`, and the loop in :mod:`janus.workers.vacation`.

See ``docs/docs/tech-spec/background-workers-runtime.md#vacation-mode``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from email.utils import parseaddr
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from janus import models
from janus.time_utils import to_naive_utc

PROPOSED = "proposed"
CONFIRMED = "confirmed"
DISMISSED = "dismissed"
CANCELLED = "cancelled"
DELIVERED = "delivered"

SOURCE_TEAMS = "teams"
SOURCE_CALENDAR = "calendar"
SOURCE_JANUS = "janus"
SOURCE_ALERT = "alert"

#: Longest vacation; it also bounds the calendar window that is watched.
MAX_DAYS = 90
#: Built-in triggers that do not run on schedule while the owner is away.
PAUSED_BUILTINS = frozenset({"builtin.briefing", "builtin.digest", "builtin.secretary"})
#: The built-in whose WhatsApp alerts are not held.
WATCH_BUILTIN = "builtin.vacation_watch"
HELD_NOTE = "The owner is on vacation: nothing was sent. The message is kept for the vacation digest."


class VacationError(ValueError):
    """A request vacation mode refuses; the message is shown to the user."""


def naive_now() -> datetime:
    """The current time in the form the ``DateTime`` columns store."""
    return datetime.now(UTC).replace(tzinfo=None)


def _zone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo((name or "UTC").strip() or "UTC")
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise VacationError(f"unknown timezone: {name}") from error


def _local_midnight(day: date, zone: ZoneInfo) -> datetime:
    midnight = to_naive_utc(datetime.combine(day, time.min, tzinfo=zone))
    assert midnight is not None
    return midnight


def local_today(tz_name: str | None, now: datetime | None = None) -> date:
    """Today's date on the owner's clock."""
    return (now or naive_now()).replace(tzinfo=UTC).astimezone(_zone(tz_name)).date()


# --- State ------------------------------------------------------------------------


def _confirmed(db: Session, user_id: int):
    return db.query(models.VacationPeriod).filter(
        models.VacationPeriod.user_id == user_id, models.VacationPeriod.status == CONFIRMED
    )


def active_period(db: Session, user_id: int, now: datetime | None = None) -> models.VacationPeriod | None:
    """Return the confirmed period the owner is in right now, if any."""
    moment = now or naive_now()
    return (
        _confirmed(db, user_id)
        .filter(models.VacationPeriod.starts_at <= moment, models.VacationPeriod.ends_at > moment)
        .first()
    )


def is_away(db: Session, user_id: int | None, now: datetime | None = None) -> bool:
    """Whether vacation mode is active for ``user_id``."""
    return user_id is not None and active_period(db, user_id, now) is not None


def held_from_devices(db: Session, user_id: int, moments: list[datetime]) -> list[bool]:
    """For each moment, whether it fell into a vacation that has begun, over or not."""
    periods = (
        db.query(models.VacationPeriod.starts_at, models.VacationPeriod.ends_at)
        .filter(models.VacationPeriod.user_id == user_id, models.VacationPeriod.status.in_((CONFIRMED, DELIVERED)))
        .all()
    )
    return [any(starts_at <= moment < ends_at for starts_at, ends_at in periods) for moment in moments]


def pauses(db: Session, definition: models.TriggerDefinition, now: datetime | None = None) -> bool:
    """Whether this built-in skips its scheduled runs because its owner is away."""
    return definition.builtin_key in PAUSED_BUILTINS and is_away(db, definition.user_id, now)


def due_period(db: Session, user_id: int, now: datetime | None = None) -> models.VacationPeriod | None:
    """Return the oldest period that is over but whose digest was not delivered yet."""
    return (
        _confirmed(db, user_id)
        .filter(models.VacationPeriod.ends_at <= (now or naive_now()))
        .order_by(models.VacationPeriod.ends_at)
        .first()
    )


def current_period(db: Session, user_id: int) -> models.VacationPeriod | None:
    """Return the period to show: active, awaiting its digest, or the next planned one."""
    return _confirmed(db, user_id).order_by(models.VacationPeriod.starts_at).first()


def proposals(db: Session, user_id: int, now: datetime | None = None) -> list[models.VacationPeriod]:
    """Return the vacations found in the calendar that wait for the owner and are not over."""
    return (
        db.query(models.VacationPeriod)
        .filter(
            models.VacationPeriod.user_id == user_id,
            models.VacationPeriod.status == PROPOSED,
            models.VacationPeriod.ends_at > (now or naive_now()),
        )
        .order_by(models.VacationPeriod.starts_at)
        .all()
    )


def get_owned(db: Session, user_id: int, period_id: int) -> models.VacationPeriod | None:
    """Return one of the owner's periods, or ``None``."""
    return (
        db.query(models.VacationPeriod)
        .filter(models.VacationPeriod.id == period_id, models.VacationPeriod.user_id == user_id)
        .first()
    )


# --- Changes ----------------------------------------------------------------------


def _bounds(start: date, end: date, tz_name: str) -> tuple[datetime, datetime]:
    if end < start:
        raise VacationError("the last day must not be before the first day")
    if (end - start).days >= MAX_DAYS:
        raise VacationError(f"a vacation can be at most {MAX_DAYS} days long")
    zone = _zone(tz_name)
    return _local_midnight(start, zone), _local_midnight(end + timedelta(days=1), zone)


def _refuse_overlap(db: Session, user_id: int, starts_at: datetime, ends_at: datetime, *, ignore: int | None) -> None:
    query = _confirmed(db, user_id).filter(
        models.VacationPeriod.starts_at < ends_at, models.VacationPeriod.ends_at > starts_at
    )
    if ignore is not None:
        query = query.filter(models.VacationPeriod.id != ignore)
    if query.first() is not None:
        raise VacationError("these dates overlap a vacation that is already planned")


def plan(
    db: Session, user_id: int, start: date, end: date, tz_name: str, *, now: datetime | None = None
) -> models.VacationPeriod:
    """Create a confirmed vacation. One that starts today starts now, so earlier mail is not collected."""
    period = models.VacationPeriod(user_id=user_id, source="manual", status=PROPOSED)
    set_dates(period, start, end, tz_name)
    _confirm(db, period, now or naive_now())
    db.add(period)
    db.commit()
    return period


def set_dates(period: models.VacationPeriod, start: date, end: date, tz_name: str) -> None:
    """Set a period's days and the moments derived from them."""
    period.starts_at, period.ends_at = _bounds(start, end, tz_name)
    period.start_date, period.end_date, period.timezone = start, end, tz_name


def _confirm(db: Session, period: models.VacationPeriod, now: datetime) -> None:
    if period.ends_at <= now:
        raise VacationError("the last day is in the past")
    period.starts_at = max(period.starts_at, now)
    _refuse_overlap(db, period.user_id, period.starts_at, period.ends_at, ignore=period.id)
    period.status = CONFIRMED


def confirm(db: Session, period: models.VacationPeriod, *, now: datetime | None = None) -> None:
    """Accept a proposal."""
    if period.status != PROPOSED:
        raise VacationError("this vacation is not waiting for confirmation")
    _confirm(db, period, now or naive_now())
    db.commit()


def dismiss(db: Session, period: models.VacationPeriod) -> None:
    """Decline a proposal; the same dates are not proposed again."""
    if period.status != PROPOSED:
        raise VacationError("this vacation is not waiting for confirmation")
    period.status = DISMISSED
    db.commit()


def reschedule(
    db: Session, period: models.VacationPeriod, start: date, end: date, *, now: datetime | None = None
) -> None:
    """Move a planned vacation. Once it has begun, only the last day can change."""
    moment = now or naive_now()
    if period.status != CONFIRMED or period.ends_at <= moment:
        raise VacationError("this vacation can no longer be changed")
    starts_at, ends_at = _bounds(start, end, period.timezone)
    if period.starts_at <= moment:
        if start != period.start_date:
            raise VacationError("the vacation has begun; only its last day can change")
        starts_at = period.starts_at
    if ends_at <= moment:
        raise VacationError("the last day is in the past; end the vacation instead")
    starts_at = max(starts_at, moment) if starts_at != period.starts_at else starts_at
    _refuse_overlap(db, period.user_id, starts_at, ends_at, ignore=period.id)
    period.start_date, period.end_date = start, end
    period.starts_at, period.ends_at = starts_at, ends_at
    db.commit()


def end(db: Session, period: models.VacationPeriod, *, now: datetime | None = None) -> None:
    """End an active vacation now (its digest follows), or cancel one that has not begun."""
    moment = now or naive_now()
    if period.status != CONFIRMED or period.ends_at <= moment:
        raise VacationError("this vacation is already over")
    if period.starts_at > moment:
        period.status = CANCELLED
    else:
        period.ends_at = moment
        period.end_date = max(period.start_date, local_today(period.timezone, moment))
    db.commit()


def delete_all_for_user(db: Session, user_id: int) -> None:
    """Delete the owner's periods and held items (no commit); used when the account is deleted."""
    for model in (models.VacationItem, models.VacationPeriod):
        db.query(model).filter(model.user_id == user_id).delete(synchronize_session=False)


# --- Holding alerts ---------------------------------------------------------------


def _run_of(db: Session, trigger_id: str | None) -> tuple[models.RuntimeTrigger | None, str | None]:
    """Return a run and the built-in key of its definition."""
    if trigger_id is None:
        return None, None
    run = db.query(models.RuntimeTrigger).filter(models.RuntimeTrigger.trigger_id == trigger_id).first()
    definition = db.get(models.TriggerDefinition, run.definition_id) if run and run.definition_id else None
    return run, definition.builtin_key if definition else None


def is_watch_run(db: Session, trigger_id: str | None) -> bool:
    """Whether a run belongs to the built-in urgent check."""
    return _run_of(db, trigger_id)[1] == WATCH_BUILTIN


def hold_alert(db: Session, user_id: int, text: str, *, trigger_id: str | None, channel: str) -> bool:
    """Keep an alert for the digest instead of sending it; ``False`` when it may be sent.

    Alerts of the urgent check go out, and so do answers to a Telegram message the owner just wrote.
    """
    period = active_period(db, user_id)
    if period is None:
        return False
    run, builtin_key = _run_of(db, trigger_id)
    if builtin_key == WATCH_BUILTIN or (run is not None and run.source == "event:telegram.message_received"):
        return False
    name = run.definition_name if run is not None else None
    db.add(
        models.VacationItem(
            period_id=period.id,
            user_id=user_id,
            source=SOURCE_JANUS,
            origin=(name or "Janus")[:200],
            sender=f"{channel} alert",
            text=text,
            occurred_at=naive_now(),
        )
    )
    db.commit()
    return True


def record_alert(db: Session, user_id: int, text: str, *, trigger_id: str, sent: bool) -> bool:
    """Remember an urgent WhatsApp alert; an unsent one is retried by the worker. ``False`` when not away."""
    period = active_period(db, user_id)
    if period is None:
        return False
    now = naive_now()
    db.add(
        models.VacationItem(
            period_id=period.id,
            user_id=user_id,
            source=SOURCE_ALERT,
            text=text,
            occurred_at=now,
            sent_at=now if sent else None,
            trigger_id=trigger_id,
        )
    )
    db.commit()
    return True


def has_queued_alert(db: Session, user_id: int, trigger_id: str) -> bool:
    """Whether a run already wrote an alert that still waits to be sent."""
    query = db.query(models.VacationItem.id).filter(
        models.VacationItem.user_id == user_id,
        models.VacationItem.trigger_id == trigger_id,
        models.VacationItem.sent_at.is_(None),
    )
    return query.first() is not None


# --- VIP senders ------------------------------------------------------------------


def vip_tokens(db: Session, user_id: int) -> tuple[str, ...]:
    """Return the owner's VIP senders, lower-cased."""
    preference = (
        db.query(models.NotificationPreference).filter(models.NotificationPreference.user_id == user_id).first()
    )
    raw = (preference.vacation_vip_senders if preference else None) or ""
    return tuple(token for part in raw.replace("\n", ",").split(",") if (token := part.strip().lower()))


def is_vip(sender: str | None, tokens: tuple[str, ...]) -> bool:
    """Whether ``sender`` is on the list.

    An entry with ``@`` is compared with the real address only (``@example.com`` matches the whole domain), so
    a display name cannot imitate it. Any other entry matches a name.
    """
    name, address = parseaddr(sender or "")
    address = address.lower()
    label = (name or (sender or "")).lower()
    for token in tokens:
        if token.startswith("@"):
            if address.endswith(token):
                return True
        elif "@" in token:
            if address == token:
                return True
        elif token in label:
            return True
    return False
