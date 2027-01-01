"""The action inbox: one owner-scoped list of what waits for the user, and the low-risk actions on it.

The inbox reads the registry of question sources (``question_sources.py``) and adds no state of its own; each
item stays owned by its model, so acting in the dashboard and from a device cannot disagree. A device token may
only take the actions its source lists (``mark_read``, ``dismiss``); approvals stay in the web app
(``risk = "needs_web"``), because approving, for example, a trigger proposal writes the fingerprint that lets an
unattended run use its tools (JAN-235). A source without a device side (mail, thread questions) is never announced.

Titles and summaries are written from outside content (mail, calendar, models), so they are cut to a
short plain-text form (``clean_text``) and documented as untrusted for every client.
"""

from __future__ import annotations

from datetime import UTC, datetime

from janus import models
from janus.schemas.inbox import InboxItem
from janus.services import question_sources, vacation_service
from janus.services.base import BaseService
from janus.services.question_sources import DeviceSide, Question
from janus.services.waiting_sources import PER_SOURCE_LIMIT, SUMMARY_CHARS, TITLE_CHARS, clean_text

#: The list's overall cap.
MAX_ITEMS = 50


class InboxError(LookupError):
    """Raised for an unknown kind or action, or an item that is not the owner's."""


def _naive_utc(moment: datetime | None) -> datetime:
    if moment is None:
        return datetime.now(UTC).replace(tzinfo=None)
    return moment.astimezone(UTC).replace(tzinfo=None) if moment.tzinfo else moment


def _item(device: DeviceSide, question: Question) -> InboxItem:
    shown = question.item
    title = shown.title if question.device_title is None else question.device_title
    summary = shown.detail if question.device_summary is None else question.device_summary
    return InboxItem(
        kind=device.kind,
        id=shown.id,
        title=clean_text(title, TITLE_CHARS) or "(untitled)",
        summary=clean_text(summary, SUMMARY_CHARS),
        created_at=_naive_utc(shown.created_at),
        risk="low" if device.actions else "needs_web",
        actions=list(device.actions),
        open_url=shown.open_url,
    )


class InboxService(BaseService):
    """Lists the owner's open items and runs the safe actions on them."""

    def list_items(self, user: models.User, *, for_device: bool = False) -> list[InboxItem]:
        """Return the owner's open items, newest first, capped at :data:`MAX_ITEMS`.

        Devices announce every item they have not seen, so a device (``for_device``) never gets the items that
        arrived during a vacation, not even afterwards: the digest covers them.
        """
        items: list[InboxItem] = []
        for source in question_sources.sources():
            device = source.device
            if device is None:
                continue
            found = [_item(device, question) for question in source.find(self.db, user, frozenset())]
            overdue = _naive_utc(None) - device.hold_back
            due = [item for item in found if _naive_utc(item.created_at) <= overdue]
            due.sort(key=lambda entry: (entry.created_at, entry.id), reverse=True)
            items += due[:PER_SOURCE_LIMIT]
        if for_device:
            held = vacation_service.held_from_devices(self.db, user.id, [_naive_utc(i.created_at) for i in items])
            items = [item for item, is_held in zip(items, held, strict=True) if not is_held]
        items.sort(key=lambda entry: (entry.created_at, entry.id), reverse=True)
        return items[:MAX_ITEMS]

    def act(self, user: models.User, kind: str, item_id: int, action: str) -> None:
        """Run ``action`` on one of the owner's items; unknown or foreign items look the same."""
        source = question_sources.for_device(kind)
        device = source.device if source is not None else None
        if device is None or action not in device.actions or device.act is None:
            raise InboxError("unknown inbox item kind or action")
        if not device.act(self.db, user, item_id):
            raise InboxError("not found")


__all__ = ["MAX_ITEMS", "InboxError", "InboxService", "clean_text"]
