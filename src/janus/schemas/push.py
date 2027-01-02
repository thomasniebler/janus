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


class PushAction(BaseModel):
    """A button pressed on a notification, with the token that notification carried."""

    token: str = Field(min_length=20, max_length=2000)
    action: str = Field(min_length=1, max_length=40)


class PushTestResult(BaseModel):
    """The outcome of a test notification."""

    ok: bool
    error: str | None = None


class PushPreferences(BaseModel):
    """What the user's devices are notified about besides the action inbox, and their quiet hours."""

    replies: bool
    questions: bool
    tasks: bool
    mail: bool
    #: Remind of what still waits for the user.
    remind: bool
    #: Full hours on the user's clock; equal hours mean no quiet time.
    quiet_start_hour: int = Field(ge=0, le=23)
    quiet_end_hour: int = Field(ge=0, le=23)
    #: The most notifications of a day, on all channels together; ``0`` means no limit.
    daily_limit: int = Field(default=30, ge=0, le=200)

    model_config = {"from_attributes": True}


class PushPreferencesInfo(PushPreferences):
    """The stored preferences with the clock the quiet hours run on."""

    timezone: str
