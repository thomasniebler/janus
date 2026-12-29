"""Let the agent talk about the owner's coaches (``coaches``, read-only) and start one (``coaches.start``).

Starting a coach asks for one approval in chat, because the coach then writes into the owner's spreadsheet on its own.
Reporting a day and undoing a change stay on the Coaches page, where each is one tap.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from langchain_core.tools import BaseTool, tool
from sqlalchemy.orm import Session

from janus.agent_toolboxes.shared import ToolContext, run_isolated_tool_mutation
from janus.connectors.google_drive import GoogleDriveError
from janus.services import coach_setup, coach_status
from janus.services.coach_plan import PlanError
from janus.services.coach_service import CoachError
from janus.tool_registry import ToolRegistryEntry

COACHES_TOOL_ID = "coaches"
COACHES_START_TOOL_ID = "coaches.start"


def build_coach_tools(context: ToolContext) -> list[BaseTool]:
    """Build the read-only coach tool for the context's user."""

    @tool("list_coaches")
    def list_coaches() -> dict[str, Any]:
        """List the user's coaches: goal, this week and the next one, the weekly verdicts, and what was shortened.

        A verdict's light is green, yellow, red or unknown, computed by fixed rules; explain it, never change it.
        Do not advise more training than the plan says, and do not diagnose complaints. The user reports a day
        or undoes a change on the Coaches page (/coaches).
        """
        overview = coach_status.get_overview(context.db, context.user.id)
        return {"coaches": [coach.model_dump(mode="json", exclude_none=True) for coach in overview.coaches]}

    return [list_coaches]


def build_coach_start_tools(context: ToolContext) -> list[BaseTool]:
    """Build the tool that starts a coach for the context's user."""

    @tool("start_coach")
    def start_coach(
        name: str,
        sheet: str | None = None,
        sheet_name: str | None = None,
        tab: str | None = None,
        weekly_units: int | None = None,
        unit_amount: float | None = None,
        unit: str = "min",
        goal: str | None = None,
        goal_date: date | None = None,
        ask_at: str = "19:30",
        may_shorten: bool = True,
    ) -> dict[str, Any]:
        """Starts a coach that asks in the evening, judges each week and only ever makes a plan easier.

        The user approves the call on a card, so do not ask for a confirmation first. Find out what the coach is for
        and where the plan is; ask only for what you do not know, and use the defaults for the rest.

        A plan in a Google Sheet: look for it yourself with search_drive (kind ``spreadsheet``), check it with
        check_plan_sheet, then pass its id or link as ``sheet``, its name as ``sheet_name`` (the user reads it on the
        card) and its ``tab``. Offer the sheets that fit as answers.
        If there is none, offer to create one with create_google_sheet, or take a habit without fixed days: then pass
        ``weekly_units`` (how often a week) and ``unit_amount`` (how long or how much each time, counted in ``unit``)
        and no ``sheet``.

        ``name`` is one or two words such as Running. ``ask_at`` is the user's local time. With ``may_shorten`` the
        coach shortens the next week after a hard one by itself, and the user can undo it.
        """

        def _start(db: Session) -> dict[str, Any]:
            coach = coach_setup.start(
                db,
                context.user.id,
                name=name,
                sheet=sheet,
                sheet_name=sheet_name,
                tab=tab,
                weekly_units=weekly_units,
                unit_amount=unit_amount,
                unit=unit,
                goal=goal,
                goal_date=goal_date,
                ask_at=ask_at,
                may_shorten=may_shorten,
            )
            return coach_status.get_info(db, coach).model_dump(mode="json", exclude_none=True)

        try:
            return {"started": run_isolated_tool_mutation(context, lambda db: db, _start), "page": "/coaches"}
        except (CoachError, PlanError, GoogleDriveError) as error:
            return {"error": str(error)}

    return [start_coach]


COACHES_ENTRY = ToolRegistryEntry(
    id=COACHES_TOOL_ID,
    # The plan's notes come out of a document.
    reads_untrusted_content=True,
    display_name="Read coaches",
    description="Read the user's coaches: their plans, weekly verdicts and changes.",
    required_capabilities=("coaches",),
    operation="read",
    risk_level="low",
    confirmation="never",
    docs_ref="tools.md#read-coaches",
    builder=lambda context: build_coach_tools(context.tool_context),
)

COACHES_START_ENTRY = ToolRegistryEntry(
    id=COACHES_START_TOOL_ID,
    # The answer holds the plan's notes, which come out of a document.
    reads_untrusted_content=True,
    display_name="Start coaches",
    description="Start a coach for a plan in a Google Sheet or a weekly habit, such as running or an instrument.",
    required_capabilities=("coaches",),
    operation="write",
    risk_level="medium",
    confirmation="required",
    docs_ref="tools.md#start-coaches",
    builder=lambda context: build_coach_start_tools(context.tool_context),
)
