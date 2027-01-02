"""Web Push subscriptions and the notifications sent to them.

A subscription belongs to one user and one browser. :meth:`PushSubscriptionService.notify_new_items`
compares what the user could be told now (``services/push_notices.py``) with the keys the device was last told
about and pushes one notification per new notice. What still waits for the user is then repeated after growing
pauses (:data:`REMIND_AFTER`), until it is settled or the reminders are used up.

The payload carries a title and a body (untrusted plain text, already cut). It is encrypted to the browser's
keys (``services/web_push.py``); the push service relays it without reading it.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from janus import models
from janus.services import (
    notification_gate,
    push_buttons,
    push_notices,
    push_preferences,
    vacation_service,
    web_push,
)
from janus.services.base import BaseService
from janus.services.push_notices import Notice
from janus.time_utils import to_naive_utc, utcnow

MAX_SUBSCRIPTIONS = 10
MAX_NAME_CHARS = 80
#: New notices announced one by one in a check; more than this become one summary notification.
MAX_SINGLE_NOTIFICATIONS = 3
#: Consecutive failed checks after which the unsent notices are given up (the subscription stays).
MAX_FAILED_CHECKS = 3
#: The pause before each reminder, counted from the notification before it. After the last one Janus gives up.
REMIND_AFTER = (timedelta(hours=1), timedelta(hours=3), timedelta(days=1), timedelta(days=1), timedelta(days=1))

Sender = Callable[[str, str, str, dict[str, Any]], web_push.PushResult]


class PushSubscriptionError(ValueError):
    """A subscription that cannot be stored; the message is shown to the user."""


def messages_for(
    notices: list[Notice], open_count: int, *, is_reminder: bool = False
) -> list[tuple[dict[str, Any], list[Notice]]]:
    """The payloads for ``notices`` (newest first) as the service worker reads them, each with what it covers."""
    if not notices:
        return []
    if len(notices) > MAX_SINGLE_NOTIFICATIONS:
        urls = {notice.url for notice in notices}
        what = "things still wait" if is_reminder else "new items are waiting"
        summary = {
            "title": "Janus",
            "body": f"{len(notices)} {what} for you.",
            "url": urls.pop() if len(urls) == 1 else "/",
            "tag": "janus-reminders" if is_reminder else "janus-inbox",
            "badge": open_count,
        }
        return [(summary, notices)]
    return [
        (
            {
                "title": f"Reminder: {notice.title}" if is_reminder else notice.title,
                "body": notice.body,
                "url": notice.url,
                "tag": notice.key,
                "badge": open_count,
            },
            [notice],
        )
        for notice in reversed(notices)  # oldest first, so the newest ends on top
    ]


class _DeviceMemory:
    """What one device has been told: its baseline and its reminders, read from and written to the row."""

    def __init__(self, record: models.PushSubscription) -> None:
        self.record = record
        self.is_new = record.seen_keys is None
        self.seen: set[str] = set(json.loads(record.seen_keys or "[]"))
        self.watched: set[str] = set(json.loads(record.watched_occasions or "[]"))
        self.reminders: dict[str, dict[str, Any]] = json.loads(record.reminders or "{}")

    def take_baseline(self, notices: list[Notice], occasions: set[str]) -> None:
        """Count what already waits as known, for a new device and for an occasion that was just switched on."""
        known = set() if self.is_new else self.watched
        self.seen |= {notice.key for notice in notices if notice.occasion in occasions - known}
        self.watched = occasions

    def told(self, notices: list[Notice], now: datetime, *, is_reminder: bool) -> None:
        """Remember that the device was shown ``notices``."""
        for notice in notices:
            self.seen.add(notice.key)
            if notice.is_reminded:
                count = self.reminders.get(notice.key, {}).get("count", 0) + 1 if is_reminder else 0
                self.reminders[notice.key] = {"count": count, "at": now.isoformat()}

    def to_remind(self, notices: list[Notice], now: datetime) -> list[Notice]:
        """The open notices whose next reminder is due."""
        due = []
        for notice in notices:
            state = self.reminders.get(notice.key)
            if state is None or state["count"] >= len(REMIND_AFTER):
                continue
            if now - datetime.fromisoformat(state["at"]) >= REMIND_AFTER[state["count"]]:
                due.append(notice)
        return due

    def save(self, notices: list[Notice]) -> None:
        """Write back what is still listed; a settled notice is forgotten."""
        keys = [notice.key for notice in notices]
        self.record.seen_keys = json.dumps([key for key in keys if key in self.seen])
        self.record.watched_occasions = json.dumps(sorted(self.watched))
        self.record.reminders = json.dumps({key: self.reminders[key] for key in keys if key in self.reminders})


class PushSubscriptionService(BaseService):
    """Stores the owner's subscriptions and sends them inbox notifications."""

    def list_subscriptions(self, user_id: int) -> list[models.PushSubscription]:
        """Return the owner's subscriptions, newest first."""
        return (
            self.db.query(models.PushSubscription)
            .filter(models.PushSubscription.user_id == user_id)
            .order_by(models.PushSubscription.id.desc())
            .all()
        )

    def subscribe(self, user_id: int, name: str, endpoint: str, p256dh: str, auth: str) -> models.PushSubscription:
        """Store (or take over) the subscription of one browser; its inbox baseline starts empty.

        A browser has one endpoint, so an endpoint that is already stored is the same device subscribing
        again, possibly as another user: the row moves to the caller and its baseline is reset.
        """
        name = name.strip()
        if not name or len(name) > MAX_NAME_CHARS:
            raise PushSubscriptionError(f"the device needs a name of at most {MAX_NAME_CHARS} characters")
        try:
            web_push.validate_endpoint(endpoint)
            web_push.validate_keys(p256dh, auth)
        except web_push.WebPushError as error:
            raise PushSubscriptionError(str(error)) from error

        record = self.db.query(models.PushSubscription).filter(models.PushSubscription.endpoint == endpoint).first()
        if record is None:
            if len(self.list_subscriptions(user_id)) >= MAX_SUBSCRIPTIONS:
                raise PushSubscriptionError(f"at most {MAX_SUBSCRIPTIONS} devices; remove one first")
            record = models.PushSubscription(endpoint=endpoint)
            self.db.add(record)
        record.user_id = user_id
        record.name = name
        record.p256dh = p256dh
        record.auth = auth
        record.seen_keys = None
        record.reminders = "{}"
        record.failure_count = 0
        record.last_error = None
        self.db.commit()
        self.db.refresh(record)
        return record

    def get(self, user_id: int, subscription_id: int) -> models.PushSubscription | None:
        """Return one of the owner's subscriptions, or ``None``."""
        return (
            self.db.query(models.PushSubscription)
            .filter(models.PushSubscription.id == subscription_id, models.PushSubscription.user_id == user_id)
            .first()
        )

    def unsubscribe(self, user_id: int, subscription_id: int) -> bool:
        """Delete one of the owner's subscriptions; return whether there was one."""
        record = self.get(user_id, subscription_id)
        if record is None:
            return False
        self.db.delete(record)
        self.db.commit()
        return True

    def delete_all(self, user_id: int) -> None:
        """Delete every subscription of the owner (no commit).

        Used when the account is deleted, and when its sessions are revoked: a device that may no longer
        sign in must not keep receiving what waits in the inbox.
        """
        self.db.query(models.PushSubscription).filter(models.PushSubscription.user_id == user_id).delete(
            synchronize_session=False
        )

    def send_test(self, record: models.PushSubscription, sender: Sender | None = None) -> web_push.PushResult:
        """Send one test notification to a subscription and record the outcome."""
        message = {
            "title": "Janus",
            "body": "Notifications work on this device.",
            "url": "/",
            "tag": "janus-test",
        }
        result = (sender or web_push.send)(record.endpoint, record.p256dh, record.auth, message)
        self._record(record, result)
        self.db.commit()
        return result

    def user_ids_with_subscriptions(self) -> list[int]:
        """Return the users that have at least one subscription."""
        rows = self.db.query(models.PushSubscription.user_id).distinct().all()
        return sorted(row[0] for row in rows)

    def notify_new_items(self, user: models.User, sender: Sender | None = None, *, now: datetime | None = None) -> int:
        """Push what is new, and what is due again, to the owner's devices; return how many notifications went out."""
        subscriptions = self.list_subscriptions(user.id)
        if not subscriptions:
            return 0
        now = to_naive_utc(now or utcnow())
        preferences = push_preferences.get(self.db, user.id)
        occasions = push_preferences.enabled_occasions(preferences)
        notices = push_notices.collect(self.db, user, occasions, now)
        # What arrives during a vacation is announced once, by the digest.
        is_away = vacation_service.is_away(self.db, user.id)
        is_silent = is_away or notification_gate.verdict(self.db, user.id, "push", now) != notification_gate.SEND
        room = notification_gate.left_today(self.db, user.id, now)
        sent = most = 0
        for record in subscriptions:
            memory = _DeviceMemory(record)
            memory.take_baseline(notices, occasions)
            if is_away:
                memory.seen, memory.reminders = {notice.key for notice in notices}, {}
            if not is_silent and not memory.is_new:
                count, is_gone = self._notify_one(
                    memory, notices, sender or web_push.send, now, preferences.remind, room
                )
                sent, most = sent + count, max(most, count)
                if is_gone:
                    self.db.delete(record)
                    continue
            memory.save(notices)
        # One notification on three devices is one on the owner's day.
        notification_gate.count(self.db, user.id, most, now)
        self.db.commit()
        return sent

    def _notify_one(  # noqa: PLR0913 - what one device's check needs
        self,
        memory: _DeviceMemory,
        notices: list[Notice],
        sender: Sender,
        now: datetime,
        remind: bool,
        room: int | None = None,
    ) -> tuple[int, bool]:
        """Push to one device; return how many notifications went out and whether the device is gone.

        At most ``room`` go out (what is left of the day's limit, the same on every device); the rest stays
        untold and waits for the next check.
        """
        record = memory.record
        # Mail is not "open": nothing but reading it elsewhere would take it off the badge.
        open_count = sum(notice.occasion != "mail" and not notice.is_held for notice in notices)
        fresh = [notice for notice in notices if notice.key not in memory.seen and not notice.is_held]
        again = memory.to_remind(notices, now) if remind else []
        batches = [(False, *entry) for entry in messages_for(fresh, open_count)]
        batches += [(True, *entry) for entry in messages_for(again, open_count, is_reminder=True)]
        sent = 0
        for index, (is_reminder, message, covered) in enumerate(batches):
            if room is not None and sent >= room:
                break
            if len(covered) == 1:
                # One notice, so its answers fit under it (``push_buttons``); a summary has none.
                message.update(push_buttons.for_notice(self.db, record.user_id, record.id, covered[0].key))
            result = sender(record.endpoint, record.p256dh, record.auth, message)
            self._record(record, result)
            if result.gone:
                return sent, True
            if not result.ok:
                if record.failure_count >= MAX_FAILED_CHECKS:
                    # Give these up, so one broken device does not retry forever.
                    for skipped_reminder, _message, skipped in batches[index:]:
                        memory.told(skipped, now, is_reminder=skipped_reminder)
                break  # otherwise the next check tries the rest again
            memory.told(covered, now, is_reminder=is_reminder)
            sent += 1
        return sent, False

    @staticmethod
    def _record(record: models.PushSubscription, result: web_push.PushResult) -> None:
        if result.ok:
            record.last_success_at = utcnow()
            record.failure_count = 0
            record.last_error = None
        else:
            record.failure_count = (record.failure_count or 0) + 1
            record.last_error = (result.error or "delivery failed")[:200]


__all__ = [
    "MAX_SUBSCRIPTIONS",
    "REMIND_AFTER",
    "PushSubscriptionError",
    "PushSubscriptionService",
    "messages_for",
]
