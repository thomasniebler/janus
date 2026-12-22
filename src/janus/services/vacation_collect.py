"""Vacation mode's collectors: Teams messages, calendar changes, and vacations found in the calendar.

Teams messages are stored nowhere else in Janus and the planner sync only covers today and tomorrow, so both
are read here, from the services themselves, while a vacation is active. A failed read is kept on the period
(``teams_error``, ``calendar_error``) so the settings page and the digest can say what may be missing; the
next read continues where the last good one stopped.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from janus import models, planner_trigger_events
from janus.services import microsoft_auth_service, vacation_service
from janus.time_utils import to_naive_utc

logger = logging.getLogger(__name__)

TEAMS_INTERVAL = timedelta(minutes=15)
CALENDAR_INTERVAL = timedelta(hours=1)
#: Re-read this much before the last message, so one that Graph lists late is not lost (duplicates are skipped).
TEAMS_OVERLAP = timedelta(minutes=5)
TEXT_CHARS = 1_000
CALENDAR_PROVIDERS = (models.Provider.GOOGLE_CALENDAR, models.Provider.MICROSOFT_CALENDAR)
#: How far ahead vacations are looked for, and the shortest one proposed.
DETECT_AHEAD = timedelta(days=60)
DETECT_MIN_DAYS = 2

#: Whole words, so a cover duty ("Urlaubsvertretung") or a "holiday party" on one day proposes nothing.
_VACATION_TITLE = re.compile(
    r"\b(?:vacation|holidays?|annual leave|on leave|time off|pto|ooo|out[ -]of[ -](?:the[ -])?office"
    r"|\w*urlaub|(?:betriebs)?ferien|abwesend|abwesenheit)\b",
    re.IGNORECASE,
)


def _error_text(error: Exception) -> str:
    return (str(error).splitlines() or [""])[0][:250] or error.__class__.__name__


def _due(last: datetime | None, interval: timedelta, now: datetime) -> bool:
    return last is None or now - last >= interval


def _known_ids(db: Session, period_id: int, source: str) -> set[str]:
    rows = db.query(models.VacationItem.external_id).filter(
        models.VacationItem.period_id == period_id, models.VacationItem.source == source
    )
    return {external_id for (external_id,) in rows}


# --- Teams ------------------------------------------------------------------------


def teams_available(user: models.User) -> bool:
    """Whether Teams can be read for ``user``: the Microsoft sign-in is instance-wide and for admins only."""
    return bool(user.is_admin and microsoft_auth_service.is_connected())


def _chat_label(message: dict[str, Any]) -> str:
    if message.get("chat_topic"):
        return str(message["chat_topic"])
    if message.get("chat_type") == "oneOnOne":
        return "direct chat"
    return "group chat with " + ", ".join((message.get("chat_members") or [])[:5])


def collect_teams(db: Session, user: models.User, period: models.VacationPeriod, now: datetime) -> int:
    """Store the new Teams messages of the period; return how many there were."""
    since = max(period.starts_at, (period.teams_read_until or period.starts_at) - TEAMS_OVERLAP)
    period.teams_checked_at = now
    try:
        token = microsoft_auth_service.get_graph_token()
        own_id = microsoft_auth_service.decode_token_claims(token).get("oid")
        client = microsoft_auth_service.build_graph_client()
        try:
            messages = client.list_chat_messages_since(since, exclude_user_id=own_id)
        finally:
            client.close()
    except Exception as error:  # noqa: BLE001 - an unreadable service must not stop the vacation loop
        logger.warning("Vacation mode could not read Teams: %s", error.__class__.__name__)
        period.teams_error = _error_text(error)
        db.commit()
        return 0
    known = _known_ids(db, period.id, vacation_service.SOURCE_TEAMS)
    added = 0
    for message in messages:
        occurred_at = to_naive_utc(datetime.fromisoformat(message["created"]))
        external_id = f"{message['chat_id']}:{message['id']}"[:500]
        if occurred_at is None or occurred_at >= period.ends_at or external_id in known:
            continue
        known.add(external_id)
        added += 1
        db.add(
            models.VacationItem(
                period_id=period.id,
                user_id=user.id,
                source=vacation_service.SOURCE_TEAMS,
                external_id=external_id,
                origin=_chat_label(message)[:200],
                sender=(message.get("from") or "unknown sender")[:200],
                text=message["text"][:TEXT_CHARS],
                occurred_at=occurred_at,
            )
        )
    period.teams_read_until = now
    period.teams_error = None
    db.commit()
    return added


# --- Calendar ---------------------------------------------------------------------


def _calendar_accounts(db: Session, user_id: int) -> list[models.PlannerAccount]:
    return (
        db.query(models.PlannerAccount)
        .filter(
            models.PlannerAccount.user_id == user_id,
            models.PlannerAccount.is_active,
            models.PlannerAccount.provider.in_(CALENDAR_PROVIDERS),
        )
        .order_by(models.PlannerAccount.id)
        .all()
    )


def _fetch_events(db: Session, account: models.PlannerAccount, start: datetime, end: datetime) -> list[dict[str, Any]]:
    # Imported lazily: the planner service imports most of the service layer.
    from janus.planner_service import PlannerService

    connector: Any = PlannerService(db).get_connector(account)
    events = connector.fetch_events(start.replace(tzinfo=UTC), end.replace(tzinfo=UTC))
    return [planner_trigger_events.to_utc(event) for event in events]


def _moment(value: datetime | None) -> str:
    return value.isoformat(timespec="minutes") if value else ""


def _describe(entry: list[str]) -> str:
    summary, start, end, location = entry
    where = f", {location}" if location else ""
    return f"{summary} ({start} to {end} UTC{where})"


def _changes(before: dict[str, list[str]], after: dict[str, list[str]]) -> list[tuple[str, str]]:
    """Return ``(event id, description)`` of every added, changed and removed event."""
    found = []
    for event_id, entry in after.items():
        old = before.get(event_id)
        if old is None:
            found.append((event_id, f"New event: {_describe(entry)}"))
        elif old != entry:
            found.append((event_id, f"Changed event: {_describe(old)} is now {_describe(entry)}"))
    found.extend(
        (event_id, f"Cancelled or removed event: {_describe(entry)}")
        for event_id, entry in before.items()
        if event_id not in after
    )
    return found


def collect_calendar(db: Session, user: models.User, period: models.VacationPeriod, now: datetime) -> int:
    """Store what changed in the owner's calendars since the last read; return how many changes there were.

    The first read of an account is its baseline. The window is fixed for the period, so events only appear or
    vanish because someone changed them.
    """
    window_end = period.starts_at + timedelta(days=vacation_service.MAX_DAYS)
    snapshot: dict[str, dict[str, list[str]]] = dict(period.calendar_snapshot or {})
    errors: list[str] = []
    added = 0
    for account in _calendar_accounts(db, user.id):
        key = str(account.id)
        try:
            events = _fetch_events(db, account, period.starts_at, window_end)
        except Exception as error:  # noqa: BLE001 - one unreachable calendar must not stop the others
            logger.warning("Vacation mode could not read calendar account %s: %s", key, error.__class__.__name__)
            errors.append(f"{account.name}: {_error_text(error)}")
            continue
        current = {
            str(event["external_id"]): [
                str(event.get("summary") or "No Title"),
                _moment(event.get("start_time")),
                _moment(event.get("end_time")),
                str(event.get("location") or ""),
            ]
            for event in events
        }
        for event_id, text in _changes(snapshot[key], current) if key in snapshot else ():
            added += 1
            db.add(
                models.VacationItem(
                    period_id=period.id,
                    user_id=user.id,
                    source=vacation_service.SOURCE_CALENDAR,
                    external_id=f"{key}:{event_id}"[:460] + f"@{now.isoformat()}",
                    origin=str(account.name or "Calendar")[:200],
                    text=text[:TEXT_CHARS],
                    occurred_at=now,
                )
            )
        snapshot[key] = current
    period.calendar_snapshot = snapshot
    period.calendar_checked_at = now
    period.calendar_error = "; ".join(errors)[:300] or None
    db.commit()
    return added


def collect(
    db: Session, user: models.User, period: models.VacationPeriod, now: datetime, *, force: bool = False
) -> int:
    """Read every source that is due (all of them with ``force``); return the number of new items."""
    added = 0
    if teams_available(user) and (force or _due(period.teams_checked_at, TEAMS_INTERVAL, now)):
        added += collect_teams(db, user, period, now)
    if force or _due(period.calendar_checked_at, CALENDAR_INTERVAL, now):
        added += collect_calendar(db, user, period, now)
    return added


# --- Vacations in the calendar ----------------------------------------------------


def _event_days(event: dict[str, Any], tz_name: str) -> tuple[date, date] | None:
    """First and last day of an event.

    An all-day event runs from midnight to midnight of the calendar's timezone, which in UTC may be any time of
    day; the nearest UTC midnight is the calendar's date.
    """
    start, end = event.get("start_time"), event.get("end_time")
    if start is None or end is None or end <= start:
        return None
    if event.get("all_day"):
        half_day = timedelta(hours=12)
        return (start + half_day).date(), (end + half_day).date() - timedelta(days=1)
    first = vacation_service.local_today(tz_name, start)
    return first, vacation_service.local_today(tz_name, end - timedelta(minutes=1))


def _only_weekend_between(end: date, start: date) -> bool:
    gap = [end + timedelta(days=offset) for offset in range(1, (start - end).days)]
    return all(day.weekday() >= 5 for day in gap)


def find_vacations(events: list[dict[str, Any]], tz_name: str) -> list[tuple[date, date, str]]:
    """Return ``(first day, last day, title)`` of the vacations among ``events``.

    Matching events that touch, overlap, or are separated only by a weekend are one vacation.
    """
    spans = sorted(
        (days[0], days[1], str(event.get("summary")))
        for event in events
        if _VACATION_TITLE.search(str(event.get("summary") or "")) and (days := _event_days(event, tz_name))
    )
    merged: list[tuple[date, date, str]] = []
    for first, last, title in spans:
        if merged and (first <= merged[-1][1] or _only_weekend_between(merged[-1][1], first)):
            merged[-1] = (merged[-1][0], max(last, merged[-1][1]), merged[-1][2])
        else:
            merged.append((first, last, title))
    return [span for span in merged if DETECT_MIN_DAYS <= (span[1] - span[0]).days + 1 <= vacation_service.MAX_DAYS]


def propose_from_calendar(db: Session, user: models.User, tz_name: str, now: datetime) -> int:
    """Propose the vacations found in the owner's calendars; return how many are new.

    Dates that overlap any earlier period are skipped, so a dismissed or cancelled vacation does not come back;
    a proposal still waiting follows its calendar event.
    """
    events: list[dict[str, Any]] = []
    for account in _calendar_accounts(db, user.id):
        try:
            events.extend(_fetch_events(db, account, now, now + DETECT_AHEAD))
        except Exception as error:  # noqa: BLE001 - one unreachable calendar must not stop the others
            logger.warning("Could not look for vacations in account %s: %s", account.id, error.__class__.__name__)
    today = vacation_service.local_today(tz_name, now)
    created = 0
    for first, last, title in find_vacations(events, tz_name):
        first = max(first, today)
        if last < first:
            continue
        overlapping = (
            db.query(models.VacationPeriod)
            .filter(
                models.VacationPeriod.user_id == user.id,
                models.VacationPeriod.start_date <= last,
                models.VacationPeriod.end_date >= first,
            )
            .all()
        )
        if any(period.status != vacation_service.PROPOSED for period in overlapping):
            continue
        period = overlapping[0] if overlapping else None
        if period is None:
            period = models.VacationPeriod(user_id=user.id, source="calendar", status=vacation_service.PROPOSED)
            db.add(period)
            created += 1
        vacation_service.set_dates(period, first, last, tz_name)
        period.title = title[:200]
    db.commit()
    return created


__all__ = [
    "collect",
    "collect_calendar",
    "collect_teams",
    "find_vacations",
    "propose_from_calendar",
    "teams_available",
]
