"""Calendar-focused Janus agent tools."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date as date_type
from datetime import datetime, timedelta
from typing import Any

from langchain_core.tools import BaseTool, tool
from sqlalchemy import or_, select
from sqlalchemy.orm import Query, Session

from janus import database, models, time_utils
from janus.agent_toolboxes.shared import ToolContext, iso, run_isolated_tool_mutation
from janus.services import event_calendars, google_calendar_service, tool_undo
from janus.services.google_calendar_service import GoogleCalendarWriter
from janus.tool_registry import ToolRegistryEntry


def owned_calendar_events(db: Session, user_id: int) -> Query:
    """Calendar events the user owns: from their planner accounts, or their own reminders.

    Synced events belong to the owner of their planner account. A synthetic
    reminder event has no planner account; it belongs to the owner of the
    reminder's source email account, as reminder memory does (JAN-296).
    """
    planner_accounts = select(models.PlannerAccount.id).where(models.PlannerAccount.user_id == user_id)
    reminder_events = (
        select(models.ReminderMemory.synthetic_calendar_event_id)
        .join(models.EmailRecord, models.ReminderMemory.source_email_id == models.EmailRecord.id)
        .join(models.EmailAccount, models.EmailRecord.account_id == models.EmailAccount.id)
        .where(
            models.EmailAccount.user_id == user_id,
            models.ReminderMemory.synthetic_calendar_event_id.is_not(None),
        )
    )
    return db.query(models.CalendarEvent).filter(
        or_(
            models.CalendarEvent.planner_account_id.in_(planner_accounts),
            models.CalendarEvent.id.in_(reminder_events),
        )
    )


def build_calendar_tools(context: ToolContext) -> list[BaseTool]:
    """Build tools for listing and reading the context user's calendar events."""
    db = context.db
    user_id = context.user.id

    accounts = {
        account.id: account
        for account in db.query(models.PlannerAccount).filter(models.PlannerAccount.user_id == user_id)
    }

    def _calendar_name(row: models.CalendarEvent) -> str | None:
        return event_calendars.of_event(accounts.get(row.planner_account_id), row.external_id)["calendar_name"]

    @tool("list_calendar_events")
    def list_calendar_events(date: str | None = None, lookahead_days: int = 0) -> list[dict[str, Any]]:
        """Lists the user's calendar events for a date range, each with the name of the calendar it is in."""
        base_date = date_type.fromisoformat(date) if date else time_utils.utcnow().date()
        start = datetime.combine(base_date, datetime.min.time())
        end = start + timedelta(days=max(0, lookahead_days) + 1)
        rows = (
            owned_calendar_events(db, user_id)
            .filter(models.CalendarEvent.start_time >= start, models.CalendarEvent.start_time < end)
            .order_by(models.CalendarEvent.start_time.asc())
            .all()
        )
        return [
            {
                "id": row.id,
                "summary": row.summary,
                "start_time": iso(row.start_time),
                "end_time": iso(row.end_time),
                "location": row.location,
                "calendar": _calendar_name(row),
            }
            for row in rows
        ]

    @tool("get_event_detail")
    def get_event_detail(event_id: int) -> dict[str, Any]:
        """Returns full detail for a single event."""
        # Another user's event answers exactly like a missing one (JAN-137).
        row = owned_calendar_events(db, user_id).filter(models.CalendarEvent.id == event_id).first()
        if row is None:
            raise ValueError(f"event {event_id} not found")
        return {
            "id": row.id,
            "planner_account_id": row.planner_account_id,
            "external_id": row.external_id,
            "summary": row.summary,
            "start_time": iso(row.start_time),
            "end_time": iso(row.end_time),
            "location": row.location,
            "description": row.description,
            "source_type": row.source_type.value,
            "calendar": _calendar_name(row),
        }

    @tool("calendar_change_permission")
    def calendar_change_permission() -> str:
        """Says what the user must do before Janus can create, change or delete Google Calendar events.

        Use it when the user wants a calendar entry made or changed: the permission is missing at the moment.
        """
        return google_calendar_service.NOT_ALLOWED

    tools: list[BaseTool] = [list_calendar_events, get_event_detail]
    if google_calendar_service.needs_permission(db, user_id):
        tools.append(calendar_change_permission)
    return tools


def build_calendar_write_tools(context: ToolContext) -> list[BaseTool]:
    """Build the tools that change the context user's Google Calendar."""
    user_id = context.user.id

    def _write(action: Callable[[GoogleCalendarWriter], dict[str, Any]]) -> dict[str, Any]:
        return run_isolated_tool_mutation(context, lambda db: GoogleCalendarWriter(db, user_id), action)

    @tool("create_calendar_event")
    def create_calendar_event(
        title: str,
        start: str,
        end: str | None = None,
        location: str | None = None,
        description: str | None = None,
        calendar: str | None = None,
    ) -> dict[str, Any]:
        """Creates one event in the user's Google Calendar. The user approves the call on a card, so do not ask first.

        ``start`` and ``end`` are local wall-clock times such as ``2027-03-05T14:00``, read in the calendar's own
        timezone; add an offset only when another one is meant. A plain date such as ``2027-03-05`` makes an all-day
        event, and ``end`` is then its last day. Without ``end`` it takes one hour or one day. ``calendar`` is a
        calendar's name; left out, the event goes where the user wants new events, or into the main calendar.
        Guests and repeating events are not supported.
        """
        default = event_calendars.default(context.db, user_id)
        target = calendar or (default.id if default else None)
        return _write(
            lambda writer: writer.create(
                title=title, start=start, end=end, location=location, description=description, calendar=target
            )
        )

    @tool("update_calendar_event")
    def update_calendar_event(
        event_id: int,
        current_title: str,
        title: str | None = None,
        start: str | None = None,
        end: str | None = None,
        location: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Changes one Google Calendar event; fields left out stay as they are. The user approves the call on a card.

        ``event_id`` and ``current_title`` come from list_calendar_events. Times work as in create_calendar_event; a
        new ``start`` alone keeps the length. Of a repeating event only this one occurrence changes. Guests are not
        notified.
        """

        def change(writer: GoogleCalendarWriter) -> dict[str, Any]:
            before = writer.before_change(event_id, current_title) if tool_undo.wanted() else None
            changed = writer.update(
                event_id,
                current_title,
                title=title,
                start=start,
                end=end,
                location=location,
                description=description,
            )
            if before is not None:
                tool_undo.offer(
                    context.db.get_bind(),
                    user_id,
                    "update_calendar_event",
                    tool_undo.EVENT_CHANGED,
                    before,
                    conversation_id=context.conversation_id,
                )
            return changed

        return _write(change)

    @tool("delete_calendar_event")
    def delete_calendar_event(event_id: int, current_title: str) -> dict[str, Any]:
        """Deletes one Google Calendar event. The user approves the call on a card.

        ``event_id`` and ``current_title`` come from list_calendar_events. Of a repeating event only this one
        occurrence is deleted. Guests are not notified.
        """
        return _write(lambda writer: writer.delete(event_id, current_title))

    return [create_calendar_event, update_calendar_event, delete_calendar_event]


def _approval_note(user_id: int, tool_name: str, args: dict[str, Any]) -> str | None:
    """Name the calendar a call would change on its approval card."""
    db = database.SessionLocal()
    try:
        return event_calendars.approval_note(db, user_id, tool_name, args)
    finally:
        db.close()


CALENDAR_WRITE_ENTRY = ToolRegistryEntry(
    id="calendar.write",
    # The answer is Google's current event: on a shared calendar others may have written its text.
    reads_untrusted_content=True,
    display_name="Change Google Calendar",
    description="Create, change and delete events in the user's Google Calendar.",
    required_capabilities=("calendar.write",),
    operation="write",
    risk_level="medium",
    confirmation="required",
    docs_ref="tools.md#change-google-calendar",
    approval_note=_approval_note,
    builder=lambda context: build_calendar_write_tools(context.tool_context),
    enabled_when=lambda context: "calendar.write" in context.tool_context.connected_capabilities,
)
