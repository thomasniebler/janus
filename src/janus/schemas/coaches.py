"""Schemas for coaches. Names, notes and cell texts come from the owner's documents: untrusted plain text."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Light = Literal["green", "yellow", "red", "unknown"]
Result = Literal["as_planned", "shorter", "dropped"]
Effort = Literal["easy", "medium", "hard"]
Quality = Literal["good", "medium", "bad"]
Stress = Literal["low", "medium", "high"]

Sport = Literal["running", "trail_running", "walking", "cycling", "swimming", "strength", "other"]

_COLUMN = r"^[A-Z]{1,2}$"


def _as_utc(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


class SheetColumns(BaseModel):
    """Which column of the tab holds what, as letters."""

    header_row: int = Field(ge=1, le=20)
    week: str = Field(pattern=_COLUMN)
    days: list[str] = Field(min_length=7, max_length=7)
    actual: str | None = Field(default=None, pattern=_COLUMN)
    feedback: str | None = Field(default=None, pattern=_COLUMN)
    note: str | None = Field(default=None, pattern=_COLUMN)
    phase: str | None = Field(default=None, pattern=_COLUMN)


class SheetFile(BaseModel):
    """A spreadsheet to choose from."""

    id: str
    name: str
    modified_at: datetime | None = None


class PlannedDay(BaseModel):
    """One planned day of a sheet."""

    day: date
    amount: float


class SheetPreview(BaseModel):
    """What a coach found in a spreadsheet. ``error`` says why ``columns`` is missing."""

    id: str
    title: str
    tabs: list[str]
    tab: str | None = None
    columns: SheetColumns | None = None
    #: The headings by column letter, for changing a column by its name.
    labels: dict[str, str] = Field(default_factory=dict)
    weeks: int = 0
    #: The first day of the first and of the last week.
    first_week: date | None = None
    last_week: date | None = None
    #: The planned days of this week, or of the nearest one, to recognise the plan by.
    sample: list[PlannedDay] = Field(default_factory=list)
    error: str | None = None


class CoachRules(BaseModel):
    """The limits of the traffic light and of the shortening."""

    min_done_percent: int = Field(default=70, ge=30, le=100)
    max_hard: int = Field(default=2, ge=1, le=7)
    yellow_cut: int = Field(default=20, ge=0, le=50)
    red_cut: int = Field(default=50, ge=10, le=100)


class CoachCreate(BaseModel):
    """Start a coach, from a spreadsheet or with a number of units per week."""

    name: str = Field(min_length=1, max_length=80, pattern=r"\S")
    goal: str | None = Field(default=None, max_length=300)
    goal_date: date | None = None
    #: A key of ``services/coach_definitions.DEFINITIONS``.
    kind: str = Field(default="training", min_length=1, max_length=20)
    source: Literal["sheet", "weekly"]
    unit: str = Field(default="min", min_length=1, max_length=20)
    weekly_units: int | None = Field(default=None, ge=1, le=7)
    unit_amount: float | None = Field(default=None, gt=0, le=10000)
    sheet_id: str | None = Field(default=None, max_length=200, pattern=r"^[A-Za-z0-9_-]+$")
    sheet_title: str | None = Field(default=None, max_length=300)
    sheet_tab: str | None = Field(default=None, max_length=200)
    sheet_columns: SheetColumns | None = None
    timezone: str = Field(default="UTC", max_length=64)
    ask_at: str = Field(default="19:30", max_length=5)
    may_shorten: bool = True


class CoachUpdate(BaseModel):
    """Changed settings; fields left out stay."""

    name: str | None = Field(default=None, min_length=1, max_length=80, pattern=r"\S")
    goal: str | None = Field(default=None, max_length=300)
    goal_date: date | None = None
    status: Literal["active", "paused"] | None = None
    weekly_units: int | None = Field(default=None, ge=1, le=7)
    unit_amount: float | None = Field(default=None, gt=0, le=10000)
    ask_at: str | None = Field(default=None, max_length=5)
    may_shorten: bool | None = None
    rules: CoachRules | None = None


class DayReport(BaseModel):
    """How a day went.

    ``result`` may be missing when the watch filled it in, or when only the weekly questions are answered.
    """

    result: Result | None = None
    actual: float | None = Field(default=None, ge=0, le=10000)
    effort: Effort | None = None
    complaints: bool = False
    sleep: Quality | None = None
    stress: Stress | None = None


class HoldAnswer(BaseModel):
    """Whether the complaints are gone, and whether to return to the full plan."""

    gone: bool
    full_plan: bool = False


class WatchChoice(BaseModel):
    """The sports a coach takes from the watch; none at all stops using it."""

    sports: list[Sport] = Field(max_length=7)


class PolarSignInUrl(BaseModel):
    """Polar's consent screen."""

    url: str


class WatchDay(BaseModel):
    """What the watch recorded on one day. ``time`` is the start on the watch's clock."""

    minutes: int
    km: float | None = None
    pulse: int | None = None
    time: str


class WatchSleep(BaseModel):
    """A week's average night. ``quality`` is missing with too few nights; then the coach asks."""

    nights: int
    minutes: int
    score: int | None = None
    pulse: int | None = None
    quality: Quality | None = None

    model_config = {"from_attributes": True}


class CoachWatch(BaseModel):
    """The watch as this coach uses it: ``offer`` (never asked), ``off`` or ``on``."""

    state: Literal["offer", "off", "on"]
    #: The owner's watch is connected, perhaps for another coach.
    connected: bool
    sports: list[Sport]
    #: Day and start of the last session that counts, on the watch's clock.
    last_run_day: date | None = None
    last_run_time: str | None = None
    sync_error: str | None = None
    sleep: WatchSleep | None = None


class CoachQuestion(BaseModel):
    """The question a coach waits on. With ``watch`` the amount is known; with ``sleep`` the nights are."""

    id: int
    day: date
    kind: Literal["unit", "hold", "week"]
    planned: float | None = None
    watch: WatchDay | None = None
    sleep: WatchSleep | None = None


class CoachDay(BaseModel):
    """One day of a week: the plan, and what was reported."""

    day: date
    planned: float | None = None
    #: The planned amount before the coach shortened it.
    planned_before: float | None = None
    text: str | None = None
    result: Result | None = None
    actual: float | None = None
    effort: Effort | None = None
    complaints: bool = False
    #: Set when the amount comes from the watch.
    watch: WatchDay | None = None


class CoachWeek(BaseModel):
    """One week. Without fixed days, ``days`` only holds the reported ones."""

    start: date
    end: date
    phase: str | None = None
    note: str | None = None
    days: list[CoachDay]
    planned: float
    actual: float
    units_planned: int
    units_done: int


class CoachReviewInfo(BaseModel):
    """The verdict on one week. ``reasons`` are codes: ``complaints``, ``little_done``, ``many_hard``, ``tired``."""

    id: int
    week_start: date
    light: Light
    reasons: list[str]
    planned: float
    actual: float
    units_planned: int
    units_done: int
    cut_percent: int
    cut_status: Literal["none", "suggested", "pending", "done"]

    model_config = {"from_attributes": True}


class CoachChangeInfo(BaseModel):
    """A shortened target. ``can_undo`` is false once its day is over."""

    id: int
    week_start: date
    day: date | None = None
    old: float | None = None
    new: float | None = None
    status: Literal["applied", "undone", "overruled"]
    can_undo: bool


class CoachKind(BaseModel):
    """What this kind of coach asks and may do, so that the page shows only the questions that count."""

    kind: str
    label: str
    asks_effort: bool
    asks_complaints: bool
    asks_sleep: bool
    asks_stress: bool
    can_shorten: bool


class CoachInfo(BaseModel):
    """A coach as its page shows it."""

    id: int
    name: str
    definition: CoachKind
    goal: str | None = None
    goal_date: date | None = None
    status: Literal["active", "paused"]
    source: Literal["sheet", "weekly"]
    unit: str
    weekly_units: int | None = None
    unit_amount: float | None = None
    sheet_title: str | None = None
    sheet_tab: str | None = None
    sheet_url: str | None = None
    #: Whether what is reported is written into the spreadsheet.
    writes_reports: bool = False
    timezone: str
    ask_at: str
    may_shorten: bool
    rules: CoachRules
    on_hold_since: date | None = None
    synced_at: datetime | None = None
    sync_error: str | None = None
    today: date
    question: CoachQuestion | None = None
    #: Whether today can still be reported without being asked.
    can_report_today: bool
    week: CoachWeek | None = None
    next_week: CoachWeek | None = None
    reviews: list[CoachReviewInfo]
    changes: list[CoachChangeInfo]
    #: Missing where a watch cannot be used: not set up on this server, or another unit.
    watch: CoachWatch | None = None

    _utc = field_validator("synced_at")(_as_utc)


class CoachOverview(BaseModel):
    """The owner's coaches, and whether a new one can use Google: account connected, Google Drive allowed."""

    coaches: list[CoachInfo]
    google_connected: bool
    drive_allowed: bool
