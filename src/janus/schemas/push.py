"""Schemas for Web Push subscriptions."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, Field, field_validator


def _as_utc(value: datetime | None) -> datetime | None:
    """Stored datetimes are naive UTC; serialize them with an explicit offset (JAN-394)."""
    return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


class PushConfig(BaseModel):
    """What a browser needs to subscribe."""

    #: The VAPID public key, passed to ``pushManager.subscribe`` as ``applicationServerKey``.
    public_key: str


class PushSubscriptionKeys(BaseModel):
    """The ``keys`` of a browser's ``PushSubscription``."""

    p256dh: str = Field(min_length=1, max_length=128)
    auth: str = Field(min_length=1, max_length=64)


class PushSubscriptionCreate(BaseModel):
    """A browser's ``PushSubscription.toJSON()`` plus a name for the device."""

    name: str = Field(min_length=1, max_length=80)
    endpoint: str = Field(min_length=1, max_length=1000)
    keys: PushSubscriptionKeys


class PushSubscriptionInfo(BaseModel):
    """A stored subscription. The endpoint is included so a browser can recognize its own."""

    id: int
    name: str
    endpoint: str
    created_at: datetime
    last_success_at: datetime | None = None
    last_error: str | None = None

    model_config = {"from_attributes": True}

    _utc = field_validator("created_at", "last_success_at")(_as_utc)


class PushTestResult(BaseModel):
    """The outcome of a test notification."""

    ok: bool
    error: str | None = None
