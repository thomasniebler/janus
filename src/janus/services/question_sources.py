"""The registry of what can wait for the user.

A feature that asks the user something registers one :class:`QuestionSource`. The "Waiting for you" page
(``waiting_list.py``) and the action inbox of devices (``inbox_service.py``) both read the registry, so a new kind of
question is one registration and no change in either list. The sources Janus ships are in ``waiting_sources.py``.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy.orm import Session

from janus import models
from janus.schemas.inbox import InboxAction, InboxKind
from janus.schemas.waiting import WaitingItem, WaitingKind


@dataclass(frozen=True)
class Question:
    """One thing that waits, as the page shows it, and how a device words it where that differs."""

    item: WaitingItem
    device_title: str | None = None
    device_summary: str | None = None


@dataclass(frozen=True)
class DeviceSide:
    """How a source appears in the action inbox of devices.

    A device token may take only ``actions`` (``act`` runs one and answers whether the item was the owner's and
    still open). A source without actions is reviewed in the web app.
    """

    kind: InboxKind
    actions: tuple[InboxAction, ...] = ()
    act: Callable[[Session, models.User, int], bool] | None = None
    #: How long an item waits before a device hears of it.
    hold_back: timedelta = timedelta(0)


@dataclass(frozen=True)
class QuestionSource:
    """One kind of thing that waits for the user.

    ``find`` returns the open items of a user, newest first; it gets the ids of the conversations that already have
    a blocking item, so a source can leave those out. A source without ``device`` is never announced to devices.
    """

    kind: WaitingKind
    find: Callable[[Session, models.User, Collection[int]], list[Question]]
    #: Work stands still until the user answers; such sources are listed first.
    blocking: bool = False
    device: DeviceSide | None = None


_SOURCES: dict[str, QuestionSource] = {}


def register(source: QuestionSource) -> QuestionSource:
    """Add a source; a kind registers once."""
    if source.kind in _SOURCES:
        raise ValueError(f"a source for {source.kind!r} is already registered")
    _SOURCES[source.kind] = source
    return source


def sources() -> tuple[QuestionSource, ...]:
    """Every registered source, in the order of registration."""
    return tuple(_SOURCES.values())


def for_device(kind: str) -> QuestionSource | None:
    """The source a device knows as ``kind``."""
    return next((s for s in _SOURCES.values() if s.device is not None and s.device.kind == kind), None)


__all__ = ["DeviceSide", "Question", "QuestionSource", "for_device", "register", "sources"]
