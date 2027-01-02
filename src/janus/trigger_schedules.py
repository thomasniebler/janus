"""When a schedule is due: its next occurrence, and how many passed unrun.

``trigger_definition_service`` stores and enqueues; this module only does the arithmetic on a definition's
``schedule`` (``{"type": "daily", "time", "days"}``, ``{"type": "interval", "minutes"}`` or a one-time follow-up).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from janus import models
from janus.time_utils import to_naive_utc

SCHEDULE_DAILY = "daily"
SCHEDULE_INTERVAL = "interval"
#: A single occurrence at ``schedule["at"]`` (UTC ISO-8601). Only Janus's own
#: chat follow-ups (``origin == "agent"``) use it (JAN-257); the scheduler never
#: enqueues it, because its one run is enqueued when the follow-up is created.
SCHEDULE_ONCE = "once"
#: Skipped occurrences are counted up to this many; a schedule that missed more shows the cap.
MAX_COUNTED_SKIPS = 500


def _utc_aware(value: datetime) -> datetime:
    """Interpret a stored naive timestamp as UTC."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def compute_next_run(kind: str, schedule: Mapping[str, Any] | None, tz_name: str, after: datetime) -> datetime | None:
    """Return the first occurrence strictly after ``after`` (naive UTC), or ``None`` if not scheduled."""
    if kind != models.TriggerDefinitionKind.SCHEDULE.value or not schedule or schedule["type"] == SCHEDULE_ONCE:
        return None
    after_utc = _utc_aware(after)
    if schedule["type"] == SCHEDULE_INTERVAL:
        return to_naive_utc(after_utc + timedelta(minutes=int(schedule["minutes"])))
    zone = ZoneInfo(tz_name)
    hour, minute = (int(part) for part in schedule["time"].split(":"))
    local_after = after_utc.astimezone(zone)
    days = set(schedule.get("days") or range(7))
    for offset in range(0, 8):
        day = (local_after + timedelta(days=offset)).date()
        if day.weekday() not in days:
            continue
        candidate = datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone)
        if candidate > local_after:
            return to_naive_utc(candidate)
    return None


def occurrences_between(
    kind: str, schedule: Mapping[str, Any] | None, tz_name: str, occurrence: datetime, moment: datetime
) -> int:
    """How many occurrences lie after ``occurrence`` and up to ``moment``, at most :data:`MAX_COUNTED_SKIPS`."""
    if schedule and schedule.get("type") == SCHEDULE_INTERVAL:
        passed = (_utc_aware(moment) - _utc_aware(occurrence)) // timedelta(minutes=int(schedule["minutes"]))
        return min(max(passed, 0), MAX_COUNTED_SKIPS)
    count, cursor = 0, occurrence
    while count < MAX_COUNTED_SKIPS:
        following = compute_next_run(kind, schedule, tz_name, cursor)
        if following is None or _utc_aware(following) > _utc_aware(moment):
            break
        count, cursor = count + 1, following
    return count


__all__ = [
    "MAX_COUNTED_SKIPS",
    "SCHEDULE_DAILY",
    "SCHEDULE_INTERVAL",
    "SCHEDULE_ONCE",
    "compute_next_run",
    "occurrences_between",
]
