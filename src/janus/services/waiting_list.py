"""Everything that waits for the user, in one list: the "Waiting for you" page and the number the owl shows.

The list reads the registry of question sources (``question_sources.py``; the shipped ones are in
``waiting_sources.py``) and adds no state. What blocks work comes first: approvals, and the questions of threads
that go on only with an answer.
"""

from __future__ import annotations

from typing import Literal, get_args

from sqlalchemy.orm import Session

from janus import models
from janus.schemas.waiting import TidyingCount, WaitingItem, WaitingList
from janus.services import question_sources, suggestion_counts
from janus.services.waiting_sources import QUESTION_WINDOW, open_questions

_TIDYING: tuple[Literal["knowledge", "wiki", "skills", "character"], ...] = get_args(
    TidyingCount.model_fields["kind"].annotation
)


def _part(db: Session, user: models.User, *, blocking: bool, asked_in: frozenset[int]) -> list[WaitingItem]:
    items = [
        question.item
        for source in question_sources.sources()
        if source.blocking is blocking
        for question in source.find(db, user, asked_in)
    ]
    items.sort(key=lambda item: item.created_at, reverse=True)
    return items


def of(db: Session, user: models.User) -> WaitingList:
    """The user's list."""
    blocking = _part(db, user, blocking=True, asked_in=frozenset())
    asked_in = frozenset(item.thread.id for item in blocking if item.thread is not None)
    calm = _part(db, user, blocking=False, asked_in=asked_in)
    counts = suggestion_counts.counts(db, user)
    return WaitingList(
        items=[*blocking, *calm],
        tidying=[TidyingCount(kind=kind, count=counts[kind]) for kind in _TIDYING if counts[kind]],
    )


__all__ = ["QUESTION_WINDOW", "of", "open_questions"]
