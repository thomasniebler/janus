"""What automations cost, and the user's daily limits for unattended work.

Usage is read from what ``llm_usage`` counts: per UTC day and surface (``llm_usage_days``) for the user's limit,
per run (``runtime_triggers``) for one automation. ``trigger_runtime`` asks :func:`reason_to_skip` before a run
calls a model; a run over a limit is skipped and the user is told once a day (:func:`tell_once`).

See ``docs/docs/tech-spec/background-workers-runtime.md#cost-and-daily-limits``.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from janus import llm_costs, models
from janus.services.conversation_service import ConversationService, JanusConversationError

#: The surfaces of ``llm_usage`` that are unattended work.
UNATTENDED_SURFACES = ("trigger", "delegated")
#: The highest limit that can be set.
MAX_DAILY_TOKENS = 1_000_000_000
NOTICE_TITLE = "Automations paused for today"
_COUNTED = ("runs", "llm_calls", "input_tokens", "output_tokens", "changed_runs")


def get(db: Session, user_id: int) -> models.AutomationBudget:
    """The user's limits, created without any on first use (no commit)."""
    row = db.query(models.AutomationBudget).filter(models.AutomationBudget.user_id == user_id).first()
    if row is None:
        row = models.AutomationBudget(user_id=user_id, daily_tokens=0, per_automation_daily_tokens=0)
        db.add(row)
        db.flush()
    return row


def _today(now: datetime | None) -> datetime:
    """Midnight of the current UTC day, naive: the day ``llm_usage_days`` counts."""
    moment = (now or datetime.now(UTC)).astimezone(UTC)
    return moment.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)


def used_today(db: Session, user_id: int, now: datetime | None = None) -> int:
    """The tokens the user's unattended work used on the current UTC day."""
    table = models.LlmUsageDay
    total = db.scalar(
        select(func.coalesce(func.sum(table.input_tokens + table.output_tokens), 0)).where(
            table.user_id == user_id, table.day == _today(now).date(), table.surface.in_(UNATTENDED_SURFACES)
        )
    )
    return int(total or 0)


def used_by_automation(db: Session, user_id: int, definition_id: int, now: datetime | None = None) -> int:
    """The tokens the runs of one automation used on the current UTC day.

    A run counts on the day a worker last took it up, not the day it was due: a run caught up after downtime
    carries the time of the occurrence it stands for. A run that works across midnight counts whole on its
    last day.
    """
    runs = models.RuntimeTrigger
    total = db.scalar(
        select(func.coalesce(func.sum(runs.input_tokens + runs.output_tokens), 0)).where(
            runs.user_id == user_id,
            runs.definition_id == definition_id,
            func.coalesce(runs.claimed_at, runs.created_at) >= _today(now),
        )
    )
    return int(total or 0)


def reason_to_skip(
    db: Session, user_id: int, definition: models.TriggerDefinition | None, now: datetime | None = None
) -> str | None:
    """Why a run must not start now, or ``None``: a limit is set and today's usage has reached it.

    Only reads: the worker's session stays open for the whole run, and a row created here would hold SQLite's
    write lock until the run ends, so every tool that writes through a session of its own would wait and fail.
    """
    budget = db.query(models.AutomationBudget).filter(models.AutomationBudget.user_id == user_id).first()
    if budget is None:
        return None
    if budget.daily_tokens and used_today(db, user_id, now) >= budget.daily_tokens:
        return f"Skipped: the daily limit of {budget.daily_tokens:,} tokens for automations is used up."
    limit = budget.per_automation_daily_tokens
    if limit and definition is not None and used_by_automation(db, user_id, definition.id, now) >= limit:
        return f"Skipped: {definition.name} has used up its daily limit of {limit:,} tokens."
    return None


def tell_once(db: Session, user_id: int, reason: str, now: datetime | None = None) -> bool:
    """Tell the user that runs are being skipped, once per UTC day (commits); returns whether a notice went out."""
    budget = get(db, user_id)
    today = _today(now).date()
    if budget.notified_day == today:
        db.commit()
        return False
    budget.notified_day = today
    message = (
        f"{reason.removeprefix('Skipped: ')} Further runs today are skipped; tomorrow they run again. "
        "You can raise or remove the limit on the Automations page."
    )
    try:
        ConversationService(db).start_digest(user_id, title=NOTICE_TITLE, message=message)
    except JanusConversationError:
        db.rollback()
        return False
    db.commit()
    return True


def info(db: Session, user_id: int, now: datetime | None = None) -> dict[str, Any]:
    """The limits with today's usage, for the Automations page (no commit)."""
    budget = get(db, user_id)
    return {
        "daily_tokens": budget.daily_tokens,
        "per_automation_daily_tokens": budget.per_automation_daily_tokens,
        "used_today": used_today(db, user_id, now),
    }


def usage_by_automation(db: Session, user_id: int, days: int, now: datetime | None = None) -> list[dict[str, Any]]:
    """Runs, tokens, estimated cost and runs that changed something, per automation, over the last ``days`` days.

    Trials are left out: they are not the automation's work. ``estimated_cost`` is ``None`` when a model that was
    used has no configured price.
    """
    runs = models.RuntimeTrigger
    since = _today(now) - timedelta(days=days - 1)
    rows = db.execute(
        select(
            runs.definition_id,
            runs.llm_model,
            func.count(runs.id),
            func.coalesce(func.sum(runs.llm_calls), 0),
            func.coalesce(func.sum(runs.input_tokens), 0),
            func.coalesce(func.sum(runs.output_tokens), 0),
            func.coalesce(func.sum(case((runs.write_calls > 0, 1), else_=0)), 0),
        )
        .where(
            runs.user_id == user_id,
            runs.definition_id.is_not(None),
            runs.dry_run.is_(False),
            runs.created_at >= since,
        )
        .group_by(runs.definition_id, runs.llm_model)
    ).all()
    by_definition: dict[int, dict[str, Any]] = {}
    usages: dict[int, list[tuple[str | None, int, int]]] = {}
    for definition_id, model, count, calls, input_tokens, output_tokens, changed in rows:
        entry = by_definition.setdefault(
            definition_id,
            {"definition_id": definition_id, **dict.fromkeys(_COUNTED, 0)},
        )
        entry["runs"] += count
        entry["llm_calls"] += calls
        entry["input_tokens"] += input_tokens
        entry["output_tokens"] += output_tokens
        entry["changed_runs"] += changed
        usages.setdefault(definition_id, []).append((model, input_tokens, output_tokens))
    for definition_id, entry in by_definition.items():
        entry["estimated_cost"] = llm_costs.total(usages[definition_id])
    return sorted(by_definition.values(), key=lambda entry: entry["definition_id"])


def delete_all_for_user(db: Session, user_id: int) -> None:
    """Delete the user's limits (no commit)."""
    db.query(models.AutomationBudget).filter(models.AutomationBudget.user_id == user_id).delete(
        synchronize_session=False
    )


__all__ = [
    "MAX_DAILY_TOKENS",
    "delete_all_for_user",
    "get",
    "info",
    "reason_to_skip",
    "tell_once",
    "usage_by_automation",
    "used_by_automation",
    "used_today",
]
