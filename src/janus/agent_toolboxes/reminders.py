"""Tools for the reminders Janus keeps from mail: list the open ones, close what is done.

A reminder is recorded while a mail is processed (``create_reminder``) and stays open until it expires. Without a
way to close it, Janus kept asking about a bill whose payment confirmation had long arrived. Every call is
owner-scoped; closing one changes nothing outside Janus.
"""

from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool, tool

from janus.agent_toolboxes.shared import ToolContext, iso
from janus.reminder_service import ReminderService
from janus.tool_registry import ToolRegistryEntry

REMINDERS_TOOL_ID = "reminders"
_LIST_LIMIT = 100


def build_reminder_tools(context: ToolContext) -> list[BaseTool]:
    """Build the reminder tools for the context's user."""
    user_id = context.user.id
    reminders = ReminderService(context.db)

    @tool("list_reminders")
    def list_reminders() -> list[dict[str, Any]]:
        """List the user's open reminders (dated obligations from mail), the next one first."""
        return [
            {
                "id": reminder.id,
                "title": reminder.title,
                "kind": reminder.kind.value,
                "due_at": iso(reminder.due_at),
                "notes": reminder.notes,
                "source_email_id": reminder.source_email_id,
            }
            for reminder in reminders.get_active_reminders(user_id)[:_LIST_LIMIT]
        ]

    @tool("complete_reminder")
    def complete_reminder(reminder_id: int) -> dict[str, Any]:
        """Close a reminder that is settled, so nobody asks about it again.

        Use it when the user says it is done, or when you found the evidence yourself (a payment
        confirmation, a booking, a reply). A later mail about the same date does not reopen it.
        """
        reminder = reminders.complete(user_id, reminder_id)
        if reminder is None:
            raise ValueError(f"open reminder {reminder_id} not found")
        return {"id": reminder.id, "title": reminder.title, "status": reminder.status.value}

    return [list_reminders, complete_reminder]


REMINDERS_ENTRY = ToolRegistryEntry(
    id=REMINDERS_TOOL_ID,
    display_name="Reminders",
    description="List the open reminders Janus took from mail (bills, deadlines, events) and close settled ones.",
    required_capabilities=(),
    operation="write",
    risk_level="low",
    confirmation="recommended",
    docs_ref="tools.md#reminders",
    builder=lambda context: build_reminder_tools(context.tool_context),
    # Titles and notes come from mail.
    reads_untrusted_content=True,
)

__all__ = ["REMINDERS_ENTRY", "REMINDERS_TOOL_ID", "build_reminder_tools"]
