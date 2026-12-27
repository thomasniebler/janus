"""Web Push subscriptions and the inbox notifications sent to them.

A subscription belongs to one user and one browser. :meth:`PushSubscriptionService.notify_new_items`
compares the owner's open inbox (:class:`~janus.services.inbox_service.InboxService`) with the keys the
device was last told about and pushes one notification per new item. The inbox stays the single source of
what waits for the user, so every source it lists is announced without knowing about push.

The payload carries the item's kind and title (untrusted plain text, already cut by the inbox). It is
encrypted to the browser's keys (``services/web_push.py``); the push service relays it without reading it.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from janus import models
from janus.schemas.inbox import InboxItem
from janus.services import vacation_service, web_push
from janus.services.base import BaseService
from janus.services.inbox_service import InboxService
from janus.time_utils import utcnow

MAX_SUBSCRIPTIONS = 10
MAX_NAME_CHARS = 80
#: New items announced one by one in a check; more than this become one summary notification.
MAX_SINGLE_NOTIFICATIONS = 3
#: Consecutive failed checks after which the unsent items are given up (the subscription stays).
MAX_FAILED_CHECKS = 3

KIND_TITLES: dict[str, str] = {
    "chat_approval": "Janus needs your approval",
    "coach_question": "Your coach",
    "conversation": "Janus wrote to you",
    "planner_suggestion": "Planner suggestion",
    "trigger_proposal": "Automation proposal",
    "peer_question": "Question from a peer",
    "vacation_proposal": "Turn on vacation mode?",
}

Sender = Callable[[str, str, str, dict[str, Any]], web_push.PushResult]


class PushSubscriptionError(ValueError):
    """A subscription that cannot be stored; the message is shown to the user."""


def item_key(item: InboxItem) -> str:
    """Return the key an inbox item is remembered by."""
    return f"{item.kind}:{item.id}"


def messages_for(new_items: list[InboxItem], open_count: int) -> list[dict[str, Any]]:
    """Return the notification payloads for ``new_items`` (newest first), as the service worker reads them."""
    if not new_items:
        return []
    if len(new_items) > MAX_SINGLE_NOTIFICATIONS:
        return [
            {
                "title": "Janus",
                "body": f"{len(new_items)} new items are waiting for you.",
                "url": "/",
                "tag": "janus-inbox",
                "badge": open_count,
            }
        ]
    return [
        {
            "title": KIND_TITLES.get(item.kind, "Janus"),
            "body": item.title,
            "url": item.open_url,
            "tag": item_key(item),
            "badge": open_count,
        }
        for item in reversed(new_items)  # oldest first, so the newest ends on top
    ]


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

    def notify_new_items(self, user: models.User, sender: Sender | None = None) -> int:
        """Push the owner's new inbox items to each of their devices; return how many notifications went out."""
        subscriptions = self.list_subscriptions(user.id)
        if not subscriptions:
            return 0
        items = InboxService(self.db).list_items(user)
        keys = [item_key(item) for item in items]
        sent = 0
        if vacation_service.is_away(self.db, user.id):
            # What arrives during a vacation is announced once, by the digest.
            for record in subscriptions:
                record.seen_keys = json.dumps(keys)
            self.db.commit()
            return 0
        for record in subscriptions:
            sent += self._notify_one(record, items, keys, sender or web_push.send)
        self.db.commit()
        return sent

    def _notify_one(
        self, record: models.PushSubscription, items: list[InboxItem], keys: list[str], sender: Sender
    ) -> int:
        if record.seen_keys is None:
            # The first check only records what was already waiting.
            record.seen_keys = json.dumps(keys)
            return 0
        seen = set(json.loads(record.seen_keys))
        new_items = [item for item in items if item_key(item) not in seen]
        sent = 0
        for message in messages_for(new_items, len(items)):
            result = sender(record.endpoint, record.p256dh, record.auth, message)
            self._record(record, result)
            if result.gone:
                self.db.delete(record)
                return sent
            if not result.ok:
                if record.failure_count < MAX_FAILED_CHECKS:
                    return sent  # keep the baseline: the next check tries these items again
                break  # give these items up, so one broken device does not retry forever
            sent += 1
        record.seen_keys = json.dumps(keys)
        return sent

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
    "KIND_TITLES",
    "MAX_SUBSCRIPTIONS",
    "PushSubscriptionError",
    "PushSubscriptionService",
    "item_key",
    "messages_for",
]
