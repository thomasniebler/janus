"""Create, change and delete events in the owner's Google Calendar.

Needs the optional ``calendar.events`` scope of "Connect Google". Every write goes to Google first; the stored copy
in ``calendar_events`` follows at once, so Janus sees its own change before the next planner sync, and the sync does
not report it as news. Guests are never invited or notified.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any, NamedTuple
from zoneinfo import ZoneInfo

from google.auth.exceptions import GoogleAuthError, RefreshError
from googleapiclient.errors import HttpError
from httplib2 import HttpLib2Error
from sqlalchemy.orm import Session

from janus import models, planner_trigger_events
from janus.connectors import google, google_errors
from janus.services import google_client, planner_account_service
from janus.services import oauth_connection_service as connections

NOT_ALLOWED = (
    "Janus may only read this Google Calendar so far. The user can allow changes once: "
    "Settings → Connections → Calendar & tasks (/settings?tab=connections&sub=calendar), "
    "button “Allow calendar changes”, and leave the calendar boxes ticked on Google's page. "
    "Then ask again. Outlook calendars stay read-only."
)

_WRITER_ROLES = frozenset({"owner", "writer"})
_DEFAULT_LENGTH = timedelta(hours=1)
_ONE_DAY = timedelta(days=1)
_GONE = frozenset({404, 410})


class GoogleCalendarWriteError(ValueError):
    """A change was not made; the message is safe to show the owner."""


class _EventGoneError(GoogleCalendarWriteError):
    """Google no longer has the event."""


class _Calendar(NamedTuple):
    #: The id as the planner sync stores it (``primary`` for the main calendar's alias).
    id: str
    name: str
    synced: bool


def is_allowed(db: Session, user_id: int) -> bool:
    """Whether the owner's Google connection may change calendar events."""
    connection = connections.get_connection(db, user_id, connections.GOOGLE)
    granted = bool(connection and google_client.CALENDAR_WRITE_SCOPE in (connection.scopes or []))
    return granted and _active_account(db, user_id) is not None


def needs_permission(db: Session, user_id: int) -> bool:
    """Whether a Google Calendar is connected, but only for reading."""
    return _active_account(db, user_id) is not None and not is_allowed(db, user_id)


def _active_account(db: Session, user_id: int) -> models.PlannerAccount | None:
    account = planner_account_service.get_google_calendar_account_for_user(db, user_id)
    return account if account is not None and account.is_active else None


def _parse(value: str, zone: ZoneInfo) -> date | datetime:
    """A plain date, or an aware datetime; a time without an offset is meant in ``zone``."""
    text = value.strip()
    try:
        if len(text) == len("2027-03-05"):
            return date.fromisoformat(text)
        moment = datetime.fromisoformat(text)
    except ValueError as error:
        raise GoogleCalendarWriteError(f"not a date or time: {value!r}; use 2027-03-05T14:00 or 2027-03-05") from error
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=zone)


def _start_and_end(start: date | datetime, end: date | datetime | None, length: timedelta | None) -> tuple[Any, Any]:
    """The event's start and exclusive end, from an ``end`` that names the last day of an all-day event."""
    timed = isinstance(start, datetime)
    if end is None:
        if not isinstance(start, datetime):
            return start, start + (length or _ONE_DAY)
        # Through UTC: adding to a local time would stretch or shrink an event across a clock change.
        return start, (start.astimezone(UTC) + (length or _DEFAULT_LENGTH)).astimezone(start.tzinfo)
    if isinstance(end, datetime) != timed:
        raise GoogleCalendarWriteError("start and end must both be dates or both be times")
    exclusive = end if timed else end + _ONE_DAY
    if (exclusive.astimezone(UTC) <= start.astimezone(UTC)) if timed else (exclusive <= start):
        raise GoogleCalendarWriteError("the end must be after the start")
    return start, exclusive


def _google_time(value: date | datetime, zone: ZoneInfo) -> dict[str, str | None]:
    # The other form is cleared explicitly: a patch would otherwise keep it when an event turns into an all-day one.
    if isinstance(value, datetime):
        return {"dateTime": value.isoformat(), "timeZone": zone.key, "date": None}
    return {"date": value.isoformat(), "dateTime": None, "timeZone": None}


def _stored_time(value: dict[str, str]) -> date | datetime:
    return datetime.fromisoformat(value["dateTime"]) if "dateTime" in value else date.fromisoformat(value["date"])


def _title(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise GoogleCalendarWriteError("the title must not be blank")
    return cleaned


def _call[ResultT](action: Callable[[], ResultT]) -> ResultT:
    """Run one Google call, with its failure in words the owner understands."""
    try:
        return action()
    except HttpError as error:
        status = int(error.resp.status)
        reasons = google_errors.reasons(error)
        if "insufficientPermissions" in reasons or "ACCESS_TOKEN_SCOPE_INSUFFICIENT" in reasons:
            raise GoogleCalendarWriteError(NOT_ALLOWED) from error
        if "ateLimitExceeded" not in reasons and google_errors.disabled_api(error) is None:
            if status in _GONE:
                raise _EventGoneError("Google no longer has this event.") from error
            if status == 403:
                raise GoogleCalendarWriteError("Google does not let this account change that event.") from error
        if status == 429 or status >= 500 or "ateLimitExceeded" in reasons:
            raise GoogleCalendarWriteError("Google is busy right now. Try again in a moment.") from error
        raise GoogleCalendarWriteError(google_errors.explain(error)) from error
    except RefreshError as error:
        raise GoogleCalendarWriteError("Google sign-in expired. Reconnect Google in Settings → Connections.") from error
    except (OSError, HttpLib2Error, GoogleAuthError) as error:
        raise GoogleCalendarWriteError("Google could not be reached, so check the calendar before retrying.") from error


class GoogleCalendarWriter:
    """Changes to one owner's Google Calendar."""

    def __init__(self, db: Session, user_id: int) -> None:
        """Binds the writer to the owner's connected Google Calendar.

        Raises:
            GoogleCalendarWriteError: When Google is not connected or changes were not allowed.
        """
        account = _active_account(db, user_id)
        if account is None or not is_allowed(db, user_id):
            raise GoogleCalendarWriteError(NOT_ALLOWED)
        self._db = db
        self._account = account
        self._google = google.GoogleCalendarConnector(account)

    def _calendar(self, wanted: str | None) -> _Calendar:
        """The writable calendar called ``wanted``, or the main one."""
        selected = set(self._google.selected_calendar_ids())
        writable: list[_Calendar] = []
        for entry in _call(self._google.list_calendars):
            if entry["access_role"] not in _WRITER_ROLES:
                continue
            calendar_id = "primary" if entry["primary"] and "primary" in selected else entry["id"]
            found = _Calendar(calendar_id, entry["summary"], calendar_id in selected)
            if wanted is None and entry["primary"]:
                return found
            if wanted is not None and wanted.strip().casefold() in {
                entry["id"].casefold(),
                entry["summary"].casefold(),
                calendar_id.casefold(),
            }:
                return found
            writable.append(found)
        names = ", ".join(calendar.name for calendar in writable) or "none"
        raise GoogleCalendarWriteError(f"no such calendar that Janus may change; it may change: {names}")

    def _zone(self, calendar_id: str) -> ZoneInfo:
        return ZoneInfo(_call(lambda: self._google.calendar_timezone(calendar_id)))

    def _own_event(self, event_id: int, current_title: str) -> models.CalendarEvent:
        """The stored event, only if it is the one the owner saw named on the approval card."""
        row = (
            self._db.query(models.CalendarEvent)
            .filter(
                models.CalendarEvent.id == event_id,
                models.CalendarEvent.planner_account_id == self._account.id,
            )
            .first()
        )
        if row is None:
            raise GoogleCalendarWriteError(f"event {event_id} is not an event of the connected Google Calendar")
        if (row.summary or "").strip().casefold() != current_title.strip().casefold():
            raise GoogleCalendarWriteError(f"event {event_id} is called {row.summary!r}, not {current_title!r}")
        return row

    def _result(self, event: dict, row: models.CalendarEvent | None) -> dict[str, Any]:
        result = {
            "event_id": row.id if row is not None else None,
            "title": event.get("summary"),
            "start": event["start"].get("dateTime", event["start"].get("date")),
            "end": event["end"].get("dateTime", event["end"].get("date")),
            "all_day": "date" in event["start"],
            "location": event.get("location"),
            "link": event.get("htmlLink"),
        }
        if event.get("attendees"):
            result["note"] = "This event has guests. They were not notified."
        return result

    def _store(self, row: models.CalendarEvent, calendar_id: str, event: dict) -> None:
        data = planner_trigger_events.to_utc(google.event_data(calendar_id, event))
        row.external_id = data["external_id"]
        planner_trigger_events.apply(row, data, planner_trigger_events.CALENDAR_EVENT_FIELDS)
        row.all_day = data["all_day"]
        self._db.add(row)
        self._db.commit()

    def create(
        self,
        *,
        title: str,
        start: str,
        end: str | None = None,
        location: str | None = None,
        description: str | None = None,
        calendar: str | None = None,
    ) -> dict[str, Any]:
        """Create one event and return it."""
        summary = _title(title)
        target = self._calendar(calendar)
        zone = self._zone(target.id)
        first, last = _start_and_end(_parse(start, zone), _parse(end, zone) if end else None, None)
        body: dict[str, Any] = {
            "summary": summary,
            "start": {key: value for key, value in _google_time(first, zone).items() if value is not None},
            "end": {key: value for key, value in _google_time(last, zone).items() if value is not None},
        }
        body.update({key: text for key, text in (("location", location), ("description", description)) if text})
        event = _call(lambda: self._google.insert_event(target.id, body))
        row = None
        if target.synced:  # The sync removes rows of calendars it does not read.
            row = models.CalendarEvent(planner_account_id=self._account.id)
            self._store(row, target.id, event)
        return {**self._result(event, row), "calendar": target.name}

    def update(
        self,
        event_id: int,
        current_title: str,
        *,
        title: str | None = None,
        start: str | None = None,
        end: str | None = None,
        location: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Change the given fields of one event and return it."""
        row = self._own_event(event_id, current_title)
        calendar_id, google_id = row.external_id.rsplit(":", 1)
        body: dict[str, Any] = {} if title is None else {"summary": _title(title)}
        body.update({k: text for k, text in (("location", location), ("description", description)) if text is not None})
        if start or end:
            body.update(self._moved(calendar_id, google_id, start, end))
        if not body:
            raise GoogleCalendarWriteError("name at least one field to change")
        event = _call(lambda: self._google.patch_event(calendar_id, google_id, body))
        self._store(row, calendar_id, event)
        return self._result(event, row)

    def before_change(self, event_id: int, current_title: str) -> dict[str, Any]:
        """What :meth:`restore` needs to put the event back as Google has it now."""
        row = self._own_event(event_id, current_title)
        calendar_id, google_id = row.external_id.rsplit(":", 1)
        current = _call(lambda: self._google.get_event(calendar_id, google_id))
        body: dict[str, Any] = {name: current.get(name) or "" for name in ("summary", "location", "description")}
        for edge in ("start", "end"):  # A key left out would stay: an all-day event must lose its clock time.
            body[edge] = {name: current[edge].get(name) for name in ("date", "dateTime", "timeZone")}
        return {"event_id": event_id, "body": body}

    def restore(self, event_id: int, body: dict[str, Any]) -> dict[str, Any]:
        """Put back what :meth:`before_change` kept; the user's Undo, so no approval card named the event."""
        row = (
            self._db.query(models.CalendarEvent)
            .filter(
                models.CalendarEvent.id == event_id,
                models.CalendarEvent.planner_account_id == self._account.id,
            )
            .first()
        )
        if row is None:
            raise GoogleCalendarWriteError(f"event {event_id} is not an event of the connected Google Calendar")
        calendar_id, google_id = row.external_id.rsplit(":", 1)
        event = _call(lambda: self._google.patch_event(calendar_id, google_id, body))
        self._store(row, calendar_id, event)
        return self._result(event, row)

    def _moved(self, calendar_id: str, google_id: str, start: str | None, end: str | None) -> dict[str, Any]:
        """The new times; what is left out comes from the event as Google has it now."""
        zone = self._zone(calendar_id)
        current = _call(lambda: self._google.get_event(calendar_id, google_id))
        old_start, old_end = _stored_time(current["start"]), _stored_time(current["end"])
        new_start = _parse(start, zone) if start else old_start
        same_kind = isinstance(new_start, datetime) == isinstance(old_start, datetime)
        first, last = _start_and_end(
            new_start, _parse(end, zone) if end else None, old_end - old_start if same_kind else None
        )
        return {"start": _google_time(first, zone), "end": _google_time(last, zone)}

    def delete(self, event_id: int, current_title: str) -> dict[str, Any]:
        """Delete one event; one that Google no longer has counts as deleted."""
        row = self._own_event(event_id, current_title)
        calendar_id, google_id = row.external_id.rsplit(":", 1)
        with contextlib.suppress(_EventGoneError):  # Then only the stored copy is left to remove.
            _call(lambda: self._google.delete_event(calendar_id, google_id))
        title = row.summary
        self._db.delete(row)
        self._db.commit()
        return {"deleted": title}
