"""Schemas for the Year in Review endpoint."""

from typing import Literal

from pydantic import BaseModel, Field


class YearReviewTotals(BaseModel):
    """What happened in the year, counted once each."""

    mail: int
    important_mail: int
    tasks_done: int
    events: int
    #: Conversations the user started; the ones Janus opened do not count.
    conversations: int
    new_facts: int
    new_topics: int


class YearReviewMoment(BaseModel):
    """One entry on a theme's timeline."""

    kind: Literal["mail", "task", "event"]
    #: Local calendar day, ``YYYY-MM-DD``.
    date: str
    title: str
    #: Important mail; always false for tasks and events.
    important: bool


class YearReviewMonth(BaseModel):
    """One month of a theme: ``count`` covers everything, ``moments`` lists the most telling entries."""

    month: int
    count: int
    moments: list[YearReviewMoment]


class YearReviewSubtopic(BaseModel):
    """A topic filed below the theme's topic, with its own share of the activity."""

    topic_id: int
    title: str
    total: int


class YearReviewTheme(BaseModel):
    """A top-level topic and everything below it; ``topic_id`` is ``None`` for items without a topic."""

    topic_id: int | None
    title: str | None
    summary: str | None
    status: str | None
    total: int
    mail: int
    tasks: int
    events: int
    subtopics: list[YearReviewSubtopic]
    #: Always twelve entries, January first.
    months: list[YearReviewMonth]


class YearReview(BaseModel):
    """One user's year, grouped by topic, busiest theme first."""

    year: int
    timezone: str
    #: Newest first.
    available_years: list[int]
    totals: YearReviewTotals
    themes: list[YearReviewTheme]


class YearWrappedRequest(BaseModel):
    """Which year to wrap."""

    year: int | None = Field(default=None, description="Calendar year; the current one when omitted.")
    timezone: str | None = Field(default=None, description="The browser's IANA timezone for calendar days.")


class YearWrappedStats(BaseModel):
    """The rhythm of the year, from mail, finished tasks and events."""

    #: Twelve counts, January first.
    months: list[int]
    busiest_month: int | None
    #: Local calendar day, ``YYYY-MM-DD``.
    busiest_day: str | None
    busiest_day_count: int
    #: ISO weekday (Monday is 1) on which most tasks were finished.
    task_weekday: int | None
    #: Most days in a row with a finished task.
    task_streak: int


class YearWrappedTopic(BaseModel):
    """A noteworthy topic; ``line`` is the model's text about it."""

    topic_id: int
    title: str
    total: int
    peak_month: int
    line: str | None


class YearWrapped(BaseModel):
    """A playful look back: counted numbers, and words by the model (``None`` when it gave none)."""

    year: int
    #: ``provider/model`` that was asked for the words.
    model: str
    totals: YearReviewTotals
    stats: YearWrappedStats
    headline: str | None
    opening: str | None
    closing: str | None
    topics: list[YearWrappedTopic]
    #: Why the words are missing.
    error: str | None
