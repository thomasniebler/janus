"""Which calendar an event comes from, and into which one a new event goes.

Each planner account keeps the names and colours of its calendars from the last sync (``PlannerAccount.calendars``).
An imported event names its calendar in ``external_id`` (``calendar_id:event_id``), so a renamed calendar shows its new
name on every event at once. New events go into Janus itself or into a synced Google calendar the owner may write to.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, date, datetime
from typing import Any, NamedTuple

from sqlalchemy.orm import Session

from janus import models
from janus.services import google_calendar_service, planner_account_service
from janus.services.google_calendar_service import GoogleCalendarWriter

logger = logging.getLogger(__name__)

#: The name shown for events that exist only in Janus.
JANUS = "Janus"
_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
_WRITER_ROLES = frozenset({"owner", "writer"})


class UnknownCalendarError(ValueError):
    """The calendar is not one that Janus syncs and may write to."""


class EventCalendar(NamedTuple):
    """A calendar that new events can go into."""

    id: str
    name: str
    color: str | None


def remember(account: models.PlannerAccount, listed: list[dict[str, Any]]) -> None:
    """Keep the names, colours and access of the provider's calendars, Google's or Outlook's (no commit)."""
    account.calendars = [
        {
            "id": entry["id"],
            "name": entry.get("summary") or entry.get("name") or entry["id"],
            "color": color if _COLOR.fullmatch(color := entry.get("color") or "") else None,
            "primary": bool(entry.get("primary") or entry.get("is_default")),
            "writable": entry.get("access_role") in _WRITER_ROLES,
        }
        for entry in listed
    ]


def refresh(account: models.PlannerAccount, connector: Any) -> None:
    """Ask the provider for the calendars; a failure keeps the names known so far."""
    list_calendars = getattr(connector, "list_calendars", None)
    if list_calendars is None:
        return
    try:
        remember(account, list_calendars())
    except Exception as error:  # noqa: BLE001 - names are an extra: the events themselves were read
        logger.warning("Could not read the calendar names of account %s: %s", account.id, error)


def _known(account: models.PlannerAccount, calendar_id: str) -> dict[str, Any] | None:
    """The stored calendar; ``primary`` is Google's alias of the main one."""
    for entry in account.calendars or []:
        if entry["id"] == calendar_id or (calendar_id == "primary" and entry["primary"]):
            return entry
    return None


def of_event(account: models.PlannerAccount | None, external_id: str | None) -> dict[str, str | None]:
    """The name and colour of an imported event's calendar, ``None`` before the first sync that read them."""
    calendar_id = (external_id or "").rpartition(":")[0]
    entry = _known(account, calendar_id) if account is not None and calendar_id else None
    return {"calendar_name": entry["name"] if entry else None, "calendar_color": entry["color"] if entry else None}


def serialize_imported(event: models.CalendarEvent, account: models.PlannerAccount | None) -> dict[str, Any]:
    """An imported event as a planner item."""
    return {
        "id": event.id,
        "kind": models.PlannerItemKind.EVENT.value,
        "source": models.PlannerItemSource.IMPORTED.value,
        "source_label": (account.name if account else None) or "Imported",
        "read_only": True,
        "title": event.summary,
        "description": event.description,
        "start_time": event.start_time,
        "end_time": event.end_time,
        "location": event.location,
        "all_day": event.all_day,
        "confidence": None,
        "external_id": event.external_id,
        "planner_account_id": event.planner_account_id,
        **of_event(account, event.external_id),
    }


def choices(db: Session, user_id: int) -> list[EventCalendar]:
    """The calendars a new event can go into besides Janus: synced, so it shows up here, and writable."""
    account = planner_account_service.get_google_calendar_account_for_user(db, user_id)
    if account is None or not google_calendar_service.is_allowed(db, user_id):
        return []
    synced = set(account.selected_calendar_ids or ["primary"])
    return [
        EventCalendar(entry["id"], entry["name"], entry["color"])
        for entry in account.calendars or []
        if entry["writable"] and (entry["id"] in synced or (entry["primary"] and "primary" in synced))
    ]


def default(db: Session, user_id: int) -> EventCalendar | None:
    """The calendar the owner chose for new events, or ``None`` for Janus itself."""
    account = planner_account_service.get_google_calendar_account_for_user(db, user_id)
    chosen = account.write_calendar_id if account is not None else None
    return next((calendar for calendar in choices(db, user_id) if calendar.id == chosen), None)


def overview(db: Session, user_id: int) -> dict[str, Any]:
    """The choices with the chosen one, for the API."""
    chosen = default(db, user_id)
    return {
        "default_id": chosen.id if chosen else None,
        "calendars": [calendar._asdict() for calendar in choices(db, user_id)],
    }


def choose_default(db: Session, user_id: int, calendar_id: str | None) -> None:
    """Send new events to this calendar from now on, or keep them in Janus."""
    if calendar_id is not None:
        _choice(db, user_id, calendar_id)
    account = planner_account_service.get_google_calendar_account_for_user(db, user_id)
    if account is not None:
        account.write_calendar_id = calendar_id
        db.commit()


def _choice(db: Session, user_id: int, calendar_id: str) -> EventCalendar:
    for calendar in choices(db, user_id):
        if calendar.id == calendar_id:
            return calendar
    raise UnknownCalendarError("Janus cannot add events to this calendar.")


def _google_time(value: datetime, *, all_day: bool) -> str:
    moment: date | datetime = value.date() if all_day else (value if value.tzinfo else value.replace(tzinfo=UTC))
    return moment.isoformat()


def create(db: Session, user_id: int, calendar_id: str, fields: dict[str, Any]) -> dict[str, Any]:
    """Create an event in one of the owner's Google calendars and return it as a planner item.

    Raises:
        UnknownCalendarError: When the calendar is not one of :func:`choices`.
        GoogleCalendarWriteError: When Google did not take the event.
    """
    calendar = _choice(db, user_id, calendar_id)
    all_day = bool(fields.get("all_day"))
    start = _google_time(fields["start_time"], all_day=all_day)
    end = _google_time(fields["end_time"], all_day=all_day)
    # Without a length Google's writer uses its own default.
    has_length = fields["end_time"] > fields["start_time"]
    result = GoogleCalendarWriter(db, user_id).create(
        title=fields["title"],
        start=start,
        end=end if has_length else None,
        location=fields.get("location"),
        description=fields.get("description"),
        calendar=calendar.id,
    )
    row = db.get(models.CalendarEvent, result["event_id"])
    assert row is not None  # a choice is synced, so the writer stored the event  # noqa: S101
    return serialize_imported(row, db.get(models.PlannerAccount, row.planner_account_id))


def approval_note(db: Session, user_id: int, tool_name: str, args: dict[str, Any]) -> str | None:
    """For the approval card: which calendar the call would change, when its arguments do not say so."""
    account = planner_account_service.get_google_calendar_account_for_user(db, user_id)
    if account is None:
        return None
    if tool_name == "create_calendar_event":
        if args.get("calendar"):
            return None  # Shown among the arguments.
        target = default(db, user_id)
        entry = _known(account, target.id if target else "primary")
        return f"The event goes into the calendar “{entry['name']}”." if entry else None
    row = db.query(models.CalendarEvent).filter_by(id=args.get("event_id"), planner_account_id=account.id).first()
    name = of_event(account, row.external_id)["calendar_name"] if row is not None else None
    return f"The event is in the calendar “{name}”." if name else None
