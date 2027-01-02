"""Start a coach from a chat: find the plan's columns, fill in the owner's clock, and create the coach."""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from janus import builtin_triggers, models, trigger_definition_service
from janus.coaches import service as coach_service
from janus.coaches import sheet as coach_sheet
from janus.coaches.service import SHEET, WEEKLY, CoachError
from janus.schemas.coaches import CoachCreate


def owner_timezone(db: Session, user_id: int) -> str:
    """The clock of the owner's coaches, else of the morning briefing, which knows it from the browser."""
    coaches = coach_service.list_coaches(db, user_id)
    if coaches:
        return coaches[-1].timezone
    briefing = trigger_definition_service.get_builtin_definition(db, user_id, builtin_triggers.BUILTIN_BRIEFING)
    return briefing.timezone if briefing else "UTC"


def start(  # noqa: PLR0913 - the settings of a coach
    db: Session,
    user_id: int,
    *,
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
) -> models.Coach:
    """Create a coach on a spreadsheet, or with a number of units per week.

    ``sheet_name`` must be the spreadsheet's name: it is what the owner recognises on the approval card.

    Raises:
        CoachError: When the settings do not fit together, or the spreadsheet holds no plan.
        GoogleDriveError: When the spreadsheet cannot be read.
        PlanError: When its columns do not hold a plan.
    """
    if any(coach.name.casefold() == name.strip().casefold() for coach in coach_service.list_coaches(db, user_id)):
        raise CoachError("There is already a coach with this name.")
    values: dict[str, Any] = {
        "name": name.strip(),
        "goal": goal,
        "goal_date": goal_date,
        "unit": unit,
        "timezone": owner_timezone(db, user_id),
        "ask_at": ask_at,
        "may_shorten": may_shorten,
        "source": SHEET if sheet else WEEKLY,
    }
    if sheet:
        plan = coach_sheet.preview(db, user_id, sheet, tab)
        if " ".join((sheet_name or "").split()).casefold() != " ".join(plan["title"].split()).casefold():
            raise CoachError(f"The sheet is named “{plan['title']}”; pass that as sheet_name.")
        if plan["columns"] is None:
            raise CoachError(plan["error"])
        values |= {"sheet_id": plan["id"], "sheet_title": plan["title"], "sheet_tab": plan["tab"]}
        values["sheet_columns"] = plan["columns"]
    else:
        values |= {"weekly_units": weekly_units, "unit_amount": unit_amount}
    try:
        checked = CoachCreate(**values)
    except ValidationError as error:
        raise CoachError("; ".join(f"{entry['loc'][0]}: {entry['msg']}" for entry in error.errors())) from error
    return coach_service.create(db, user_id, checked.model_dump())
