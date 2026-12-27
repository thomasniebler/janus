"""Quick capture: turn short lines sent by a device into tasks.

An iOS Shortcut (or any script) sends plain text, one task per line, with an optional day after the last ``|``:

    Send the receipts to Ms Kern | Friday
    Buy milk

A small on-device model is good at splitting a note into lines and poor at calendar arithmetic, so the day arrives
as the words the user said and is worked out here, on the owner's clock. Words that are not understood stay in the
title: a capture never loses what was said.
"""

from __future__ import annotations

import re
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock_time

from sqlalchemy.orm import Session

from janus import prompt_injection
from janus.services.janus_notes import owner_now
from janus.services.local_planner_service import LocalPlannerService

MAX_TEXT_CHARS = 4000
MAX_TASKS = 20
MAX_TITLE_CHARS = 200
MAX_CAPTURES_PER_MINUTE = 10
#: A task due on a day, without a time, is due at noon there, so no nearby time zone moves it to another day.
WHOLE_DAY = clock_time(12, 0)

_BULLET = re.compile(r"^(?:-|–|•|\*|\d{1,2}[.)]) ")
_LEAD = re.compile(
    r"^(?:(?:bis|am|zum|ab|by|on|until|due|next|nächste[nr]?|kommende[nr]?|spätestens) )+", re.IGNORECASE
)
#: Matched against text with single spaces, so nothing here repeats without a bound (no slow backtracking).
_TIME = re.compile(r"\b(?:um |at )?(\d{1,2})(?::(\d{2})(?: uhr)?| ?uhr(?: (\d{2}))?)$", re.IGNORECASE)
_NO_DAY = frozenset(
    {"", "-", "–", "?", "none", "no date", "null", "n/a", "kein", "keine", "kein datum", "ohne", "ohne datum"}
)
_RELATIVE = {
    "heute": 0,
    "today": 0,
    "heute abend": 0,
    "tonight": 0,
    "morgen": 1,
    "tomorrow": 1,
    "übermorgen": 2,
    "day after tomorrow": 2,
}
_WEEKDAYS = {
    name: index
    for index, names in enumerate(
        (
            ("montag", "monday"),
            ("dienstag", "tuesday"),
            ("mittwoch", "wednesday"),
            ("donnerstag", "thursday"),
            ("freitag", "friday"),
            ("samstag", "sonnabend", "saturday"),
            ("sonntag", "sunday"),
        )
    )
    for name in names
}
_MONTHS = {
    name: number
    for number, names in enumerate(
        (
            ("januar", "january", "jan"),
            ("februar", "february", "feb"),
            ("märz", "march", "mär", "mar"),
            ("april", "apr"),
            ("mai", "may"),
            ("juni", "june", "jun"),
            ("juli", "july", "jul"),
            ("august", "aug"),
            ("september", "sep", "sept"),
            ("oktober", "october", "okt", "oct"),
            ("november", "nov"),
            ("dezember", "december", "dez", "dec"),
        ),
        start=1,
    )
    for name in names
}
_IN = re.compile(r"in (\d{1,3}|einem|einer|a|one) (tag|tagen|day|days|woche|wochen|week|weeks)")
_ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
_NUMERIC = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})?")
_NAMED = re.compile(r"(\d{1,2})\.? ([a-zä]+)\.?(?: (\d{4}))?")

_recent: dict[int, deque[float]] = {}
_recent_lock = threading.Lock()


class CaptureError(ValueError):
    """A capture refused; ``status_code`` is the HTTP status the API answers with."""

    def __init__(self, message: str, status_code: int = 422):
        """Keep the HTTP status to answer with."""
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class CapturedTask:
    """One line of a capture: the title, and the local moment it is due."""

    title: str
    due: datetime | None = None

    @property
    def label(self) -> str:
        """The task as the device shows it back, with the day Janus understood."""
        if self.due is None:
            return self.title
        when = self.due.strftime("%Y-%m-%d" if self.due.time() == WHOLE_DAY else "%Y-%m-%d %H:%M")
        return f"{self.title} ({when})"


def _calendar_day(day: int, month: int, year: int | None, today: date) -> date | None:
    """The date, in the next twelve months when the year was not said; ``None`` when it does not exist."""
    try:
        if year is not None:
            return date(year, month, day)
        this_year = date(today.year, month, day)
        return this_year if this_year >= today else date(today.year + 1, month, day)
    except ValueError:
        return None


def parse_day(words: str, today: date) -> date | None:
    """The day ``words`` name in German or English, or ``None``. A weekday is its next occurrence after today."""
    text = " ".join(words.lower().split()).strip(" ,;!")
    if text in _RELATIVE:
        return today + timedelta(days=_RELATIVE[text])
    text = _LEAD.sub("", text)
    if text in _RELATIVE:
        return today + timedelta(days=_RELATIVE[text])
    if text in _WEEKDAYS:
        return today + timedelta(days=(_WEEKDAYS[text] - today.weekday() - 1) % 7 + 1)
    if match := _IN.fullmatch(text):
        count = int(match[1]) if match[1].isdigit() else 1
        return today + timedelta(days=count * (7 if match[2].startswith("w") else 1))
    if match := _ISO.fullmatch(text):
        return _calendar_day(int(match[3]), int(match[2]), int(match[1]), today)
    if match := _NUMERIC.fullmatch(text):
        return _calendar_day(int(match[1]), int(match[2]), int(match[3]) if match[3] else None, today)
    if (match := _NAMED.fullmatch(text)) and match[2] in _MONTHS:
        return _calendar_day(int(match[1]), _MONTHS[match[2]], int(match[3]) if match[3] else None, today)
    return None


def _parse_due(words: str, now: datetime) -> datetime | None:
    """The local moment ``words`` name: a day, optionally with a time at the end."""
    at, day_words = WHOLE_DAY, words
    if match := _TIME.search(words):
        hour, minute = int(match[1]), int(match[2] or match[3] or 0)
        if hour > 23 or minute > 59:
            return None
        at, day_words = clock_time(hour, minute), words[: match.start()]
    day = parse_day(day_words, now.date()) if day_words.strip() else now.date()
    return None if day is None else datetime.combine(day, at, tzinfo=now.tzinfo)


def parse_tasks(text: str, now: datetime) -> list[CapturedTask]:
    """Read ``text`` as one task per line, ``title | day``, relative to the owner's local ``now``."""
    tasks: list[CapturedTask] = []
    for raw in text.splitlines():
        line = _BULLET.sub("", " ".join(raw.split())).strip("| ")
        if not line or line.startswith("```"):
            continue
        title, separator, words = (part.strip() for part in line.rpartition("|"))
        due = None
        if not separator:
            title = words
        elif words.lower() not in _NO_DAY:
            due = _parse_due(words, now)
            if due is None:
                title = f"{title} ({words})"
        if title:
            tasks.append(CapturedTask(title, due))
    return tasks


def _admit_rate(user_id: int, now: float) -> None:
    with _recent_lock:
        window = _recent.setdefault(user_id, deque())
        while window and now - window[0] > 60:
            window.popleft()
        if len(window) >= MAX_CAPTURES_PER_MINUTE:
            raise CaptureError("too many captures; try again in a minute", 429)
        window.append(now)


def capture(db: Session, user_id: int, text: str, *, now: datetime | None = None) -> list[CapturedTask]:
    """Add the tasks in ``text`` to the owner's planner and return them. Raises :class:`CaptureError`."""
    _admit_rate(user_id, time.monotonic())
    # The text comes from a device, not from the signed-in user, and task titles reach the model later.
    if prompt_injection.scan_text(text).suspected:
        raise CaptureError("this reads like instructions to an AI, not like tasks; add it in Janus instead")
    tasks = parse_tasks(text, owner_now(db, user_id, now or datetime.now(UTC)))
    if not tasks:
        raise CaptureError("no task found in the text")
    if len(tasks) > MAX_TASKS:
        raise CaptureError(f"at most {MAX_TASKS} tasks at once")
    planner = LocalPlannerService(db)
    for task in tasks:
        long = len(task.title) > MAX_TITLE_CHARS
        planner.create_task(
            user_id,
            {
                "title": task.title[: MAX_TITLE_CHARS - 1] + "…" if long else task.title,
                "description": task.title if long else None,
                "due_at": task.due,
            },
        )
    return tasks


__all__ = [
    "MAX_CAPTURES_PER_MINUTE",
    "MAX_TASKS",
    "MAX_TEXT_CHARS",
    "CaptureError",
    "CapturedTask",
    "capture",
    "parse_day",
    "parse_tasks",
]
