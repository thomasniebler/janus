"""Plan my day: time blocks for what is due, offered as suggestions the user accepts or skips.

No model decides anything here. The tasks are the open ones that are overdue, due today or scheduled for today,
the most pressing first; each gets the next free stretch of the working day that no event and no earlier block
takes. Every block is a pending event suggestion (``planner_suggestion_review``), so nothing reaches the plan
until the user accepts it, and a block skipped today is not offered again today.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from janus import models
from janus.services import planner_suggestion_review as review
from janus.services.local_planner_service import LocalPlannerService

#: One block, the pause kept around events and blocks, and the grid a block starts on.
BLOCK = timedelta(minutes=45)
PAUSE = timedelta(minutes=15)
GRID_MINUTES = 15
#: The working day blocks are laid into (the user's local time), and the most blocks offered at once.
DAY_STARTS, DAY_ENDS = time(9, 0), time(18, 0)
MAX_BLOCKS = 5
REASON = "Plan my day"

_URGENT = {"high": 0, "urgent": 0, "medium": 1, "normal": 1, "low": 2}


@dataclass
class DayPlan:
    """What was offered: the pending blocks, and the due tasks that found no room."""

    blocks: list[dict[str, Any]]
    due: int
    without_room: int


def _naive_utc(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


def _local_day(value: datetime | None, zone: ZoneInfo) -> date | None:
    if value is None:
        return None
    aware = value if value.tzinfo else value.replace(tzinfo=UTC)
    return aware.astimezone(zone).date()


def due_tasks(tasks: list[dict[str, Any]], today: date, zone: ZoneInfo) -> list[dict[str, Any]]:
    """Open tasks that are overdue, due today or scheduled for today: overdue first, then by priority."""
    found = []
    for task in tasks:
        due, planned = _local_day(task.get("due_at"), zone), _local_day(task.get("scheduled_for"), zone)
        if (due is not None and due <= today) or planned == today:
            overdue = due is not None and due < today
            rank = _URGENT.get(str(task.get("priority") or task.get("urgency") or "").lower(), 1)
            found.append(((not overdue, rank, due or today, str(task.get("title") or "")), task))
    return [task for _key, task in sorted(found, key=lambda pair: pair[0])]


def _round_up(moment: datetime) -> datetime:
    floored = moment.replace(second=0, microsecond=0)
    past = floored.minute % GRID_MINUTES
    if past or floored != moment:
        floored += timedelta(minutes=GRID_MINUTES - past)
    return floored


def free_blocks(busy: list[tuple[datetime, datetime]], start: datetime, end: datetime, count: int) -> list[datetime]:
    """Up to ``count`` starts of a block between ``start`` and ``end`` that keep a pause to everything in ``busy``."""
    taken = sorted(busy)
    starts: list[datetime] = []
    cursor = _round_up(start)
    while len(starts) < count and cursor + BLOCK <= end:
        clash = next((b for b in taken if b[0] - PAUSE < cursor + BLOCK and cursor < b[1] + PAUSE), None)
        if clash is None:
            starts.append(cursor)
            taken.append((cursor, cursor + BLOCK))
            cursor = _round_up(cursor + BLOCK + PAUSE)
        else:
            cursor = _round_up(clash[1] + PAUSE)
    return starts


def propose(db: Session, user_id: int, zone: ZoneInfo, *, now: datetime | None = None) -> DayPlan:
    """Offer a block for each due task that has none yet today. Commits."""
    moment = (now or datetime.now(UTC)).astimezone(zone)
    today = moment.date()
    planner = LocalPlannerService(db)
    tasks = due_tasks(planner.list_tasks(user_id, include_completed=False, include_imported=True), today, zone)

    day_start = datetime.combine(today, DAY_STARTS, zone)
    day_end = datetime.combine(today, DAY_ENDS, zone)
    # Events are listed by their start, so the list begins at midnight: a meeting that began before the
    # working day and runs into it is busy time as well.
    midnight = datetime.combine(today, time.min, zone)
    events = planner.list_events(user_id, start=_naive_utc(midnight), end=_naive_utc(day_end), include_imported=True)
    busy = [
        (_aware(event["start_time"]), _aware(event["end_time"]))
        for event in events
        if not event.get("all_day") and event.get("start_time") and event.get("end_time")
        if _aware(event["end_time"]) > day_start
    ]
    offered = {
        row.dedupe_key: row
        for row in db.query(models.PlannerSuggestion).filter(
            models.PlannerSuggestion.user_id == user_id,
            models.PlannerSuggestion.dedupe_key.like(f"dayplan:{today.isoformat()}:%"),
        )
    }
    pending = models.PlannerSuggestionStatus.PENDING
    busy += [(_aware(row.start_time), _aware(row.end_time)) for row in offered.values() if row.status == pending]

    new = [task for task in tasks if _key(today, task) not in offered][:MAX_BLOCKS]
    starts = free_blocks(busy, max(moment, day_start), day_end, len(new))
    for task, start in zip(new, starts, strict=False):
        review.record_suggestion(
            db,
            user_id,
            {
                "suggestion_type": models.PlannerSuggestionType.EVENT.value,
                "title": f"Time for: {task.get('title') or 'a task'}"[:200],
                "start_time": _naive_utc(start),
                "end_time": _naive_utc(start + BLOCK),
                "reason": REASON,
                "dedupe_key": _key(today, task),
            },
            source=models.PlannerItemSource.JANUS_AGENT,
        )
    blocks = [
        planner._serialize_suggestion(row)  # noqa: SLF001 - the one serializer of suggestions
        for row in db.query(models.PlannerSuggestion)
        .filter(
            models.PlannerSuggestion.user_id == user_id,
            models.PlannerSuggestion.status == pending,
            models.PlannerSuggestion.dedupe_key.like(f"dayplan:{today.isoformat()}:%"),
        )
        .order_by(models.PlannerSuggestion.start_time)
    ]
    return DayPlan(blocks=blocks, due=len(tasks), without_room=len(new) - len(starts))


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _key(today: date, task: dict[str, Any]) -> str:
    return f"dayplan:{today.isoformat()}:{task.get('source') or 'task'}:{task.get('id')}"
