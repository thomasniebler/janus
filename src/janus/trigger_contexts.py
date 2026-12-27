"""What the built-in mail, digest and Secretary runs are shown of what is already open: suggestions and reminders."""

from __future__ import annotations

from sqlalchemy.orm import Session

from janus import prompt_injection

#: How many pending planner suggestions a mail or digest run is shown, newest first.
_PENDING_SUGGESTION_CONTEXT_LIMIT = 40
#: How many open reminders a mail run is shown, the next one first.
_OPEN_REMINDER_CONTEXT_LIMIT = 40


def pending_suggestions(db: Session, user_id: int) -> str | None:
    """List the pending planner suggestions, so a run updates one instead of proposing it again."""
    from janus.services.planner_suggestion_review import search_pending_suggestions

    rows = search_pending_suggestions(db, user_id)
    if not rows:
        return None
    lines = []
    for row in rows[:_PENDING_SUGGESTION_CONTEXT_LIMIT]:
        when = row.get("due_at") or row.get("scheduled_for") or row.get("start_time")
        parts = [f"- id={row['id']} [{row['suggestion_type']}] {row.get('title') or 'untitled'}"]
        if when:
            parts.append(f"(on {when:%Y-%m-%d})")
        if row.get("dedupe_key"):
            parts.append(f"dedupe_hint={row['dedupe_key']}")
        lines.append(" ".join(parts))
    if len(rows) > len(lines):
        lines.append(f"... and {len(rows) - len(lines)} older ones.")
    return (
        f"Planner suggestions already awaiting my review ({len(rows)}). Do not propose these again: to add to "
        "one, propose it with the same title and dedupe_hint so the waiting one is updated.\n"
        + prompt_injection.prepared_context_block("pending planner suggestions", "\n".join(lines))
    )


def open_reminders(db: Session, user_id: int) -> str | None:
    """List the open reminders, so a mail that settles one closes it instead of adding another."""
    from janus.reminder_service import ReminderService

    reminders = ReminderService(db).get_active_reminders(user_id)[:_OPEN_REMINDER_CONTEXT_LIMIT]
    if not reminders:
        return None
    lines = [f"- id={reminder.id} {reminder.title} (due {reminder.due_at:%Y-%m-%d})" for reminder in reminders]
    return "My open reminders:\n" + prompt_injection.prepared_context_block("open reminders", "\n".join(lines))


__all__ = ["open_reminders", "pending_suggestions"]
