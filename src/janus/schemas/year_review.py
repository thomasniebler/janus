"""Schemas for the Year in Review endpoint."""

from typing import Literal

from pydantic import BaseModel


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
