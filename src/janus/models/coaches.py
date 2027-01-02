"""Coaches: what one coach works towards, its short questions, its weekly reviews, and every change it made."""

from sqlalchemy import JSON, Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint

from janus import database
from janus.time_utils import utcnow


class Coach(database.Base):
    """One coach file: goal, plan source, rhythm and limits.

    ``source`` is ``sheet`` (the plan lives in a Google spreadsheet, one row per week) or ``weekly`` (a number of
    units per week, kept here). ``plan_cache`` holds the weeks last read from the spreadsheet; the spreadsheet
    stays the valid plan and is read again before every question and change.
    """

    __tablename__ = "coaches"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(80), nullable=False)
    goal = Column(String(300), nullable=True)
    goal_date = Column(Date, nullable=True)
    status = Column(String(20), default="active", server_default="active", nullable=False)
    #: Which kind of coach this is: a key of ``services/coach_definitions.DEFINITIONS``.
    kind = Column(String(20), default="training", server_default="training", nullable=False)
    source = Column(String(20), nullable=False)
    unit = Column(String(20), default="min", server_default="min", nullable=False)
    #: ``weekly`` only: how many units a week, and how long one is.
    weekly_units = Column(Integer, nullable=True)
    unit_amount = Column(Float, nullable=True)
    #: ``sheet`` only: the spreadsheet, its tab and the columns the coach uses (``services/coach_plan.py``).
    sheet_id = Column(String(200), nullable=True)
    sheet_title = Column(String(300), nullable=True)
    sheet_tab = Column(String(200), nullable=True)
    sheet_columns = Column(JSON, nullable=True)
    plan_cache = Column(JSON, nullable=True)
    synced_at = Column(DateTime, nullable=True)
    #: Why the spreadsheet could not be read or written last time, and when to try again.
    sync_error = Column(String(300), nullable=True)
    sync_due_at = Column(DateTime, nullable=True)
    timezone = Column(String(64), default="UTC", server_default="UTC", nullable=False)
    #: Local time of the evening question, ``HH:MM``.
    ask_at = Column(String(5), default="19:30", server_default="19:30", nullable=False)
    #: Whether the coach may shorten the next week on its own.
    may_shorten = Column(Boolean, default=True, server_default="1", nullable=False)
    #: The sports taken from the owner's watch: never asked (``None``), not wanted (empty), or which ones count
    #: (``services/watch_service.py``).
    watch_sports = Column(JSON, nullable=True)
    #: Limits of the traffic light, see ``services/coach_rules.py``.
    rules = Column(JSON, nullable=True)
    #: Set while new complaints hold the plan back.
    on_hold_since = Column(Date, nullable=True)
    started_on = Column(Date, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class CoachCheckin(database.Base):
    """One day of a coach: the question it asked, and what the owner answered or logged.

    ``kind`` is ``unit`` (how did it go), ``hold`` (are the complaints gone) or ``week`` (the unit of the last day
    plus sleep and stress). ``status`` is ``open``, ``answered``, ``skipped``, ``expired`` (nobody reacted) or
    ``measured`` (the watch filled in the amount and nothing was asked yet). A skipped or expired day keeps an amount
    the watch filled in.
    """

    __tablename__ = "coach_checkins"
    __table_args__ = (UniqueConstraint("coach_id", "day", name="uq_coach_checkins_day"),)

    id = Column(Integer, primary_key=True)
    coach_id = Column(Integer, ForeignKey("coaches.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    day = Column(Date, nullable=False)
    kind = Column(String(20), default="unit", server_default="unit", nullable=False)
    status = Column(String(20), default="open", server_default="open", nullable=False, index=True)
    planned = Column(Float, nullable=True)
    #: ``as_planned``, ``shorter`` or ``dropped``.
    result = Column(String(20), nullable=True)
    actual = Column(Float, nullable=True)
    #: The amount the watch filled in; empty again once the owner reports an amount themselves.
    watch_amount = Column(Float, nullable=True)
    #: ``easy``, ``medium`` or ``hard``.
    effort = Column(String(20), nullable=True)
    complaints = Column(Boolean, nullable=True)
    #: ``good``, ``medium`` or ``bad``; asked once a week.
    sleep = Column(String(20), nullable=True)
    #: ``low``, ``medium`` or ``high``; asked once a week.
    stress = Column(String(20), nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    answered_at = Column(DateTime, nullable=True)


class CoachReview(database.Base):
    """The verdict on one week. ``reasons`` are codes the page turns into words, never free text."""

    __tablename__ = "coach_reviews"
    __table_args__ = (UniqueConstraint("coach_id", "week_start", name="uq_coach_reviews_week"),)

    id = Column(Integer, primary_key=True)
    coach_id = Column(Integer, ForeignKey("coaches.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    week_start = Column(Date, nullable=False)
    #: ``green``, ``yellow``, ``red`` or ``unknown`` (nothing was reported).
    light = Column(String(20), nullable=False)
    reasons = Column(JSON, nullable=False)
    planned = Column(Float, nullable=False)
    actual = Column(Float, nullable=False)
    units_planned = Column(Integer, nullable=False)
    units_done = Column(Integer, nullable=False)
    #: How much the next week is shortened, and whether that is ``none``, ``suggested`` (waits for the owner),
    #: ``pending`` (waits for Google) or ``done``.
    cut_percent = Column(Integer, default=0, server_default="0", nullable=False)
    cut_status = Column(String(20), default="none", server_default="none", nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class CoachChange(database.Base):
    """One value a coach changed, with the value before it, so it can be put back.

    ``kind`` is ``target`` (a planned unit), ``actual`` or ``feedback`` (what was reported, written into the
    spreadsheet). ``status`` is ``applied``, ``undone``, or ``overruled`` (the owner changed the value since).
    """

    __tablename__ = "coach_changes"

    id = Column(Integer, primary_key=True)
    coach_id = Column(Integer, ForeignKey("coaches.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    review_id = Column(Integer, ForeignKey("coach_reviews.id"), nullable=True)
    kind = Column(String(20), nullable=False)
    status = Column(String(20), default="applied", server_default="applied", nullable=False)
    week_start = Column(Date, nullable=False, index=True)
    #: Empty for a value of the whole week.
    day = Column(Date, nullable=True)
    #: ``sheet`` only: the cell in A1 notation, without the tab.
    cell = Column(String(20), nullable=True)
    old_value = Column(Text, nullable=True)
    new_value = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
