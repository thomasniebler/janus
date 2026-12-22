"""Schemas for vacation mode."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

VacationPhase = Literal["proposed", "planned", "active", "preparing_digest"]


class VacationDates(BaseModel):
    """First and last day away, both included."""

    start_date: date
    end_date: date


class VacationCreate(VacationDates):
    """Plan a vacation. ``timezone`` is the IANA name of the clock the days are read on."""

    timezone: str = Field(default="UTC", max_length=64)


class VacationPeriodInfo(VacationDates):
    """A vacation as the settings page shows it. ``title`` is a calendar event's name: untrusted plain text."""

    id: int
    phase: VacationPhase
    title: str | None = None
    timezone: str
    starts_at: datetime
    ends_at: datetime

    @field_validator("starts_at", "ends_at")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class VacationHeld(BaseModel):
    """How much is held for the digest so far."""

    mail: int = 0
    teams: int = 0
    calendar: int = 0
    janus: int = 0


class VacationStatus(BaseModel):
    """Vacation mode for the signed-in user."""

    current: VacationPeriodInfo | None = None
    proposals: list[VacationPeriodInfo] = Field(default_factory=list)
    held: VacationHeld | None = None
    vip_senders: str = ""
    #: Whether urgent alerts can reach the owner: WhatsApp alerts are set up and the trigger worker runs.
    alerts_ready: bool
    alerts_problem: Literal["whatsapp", "worker", "disabled"] | None = None
    teams_available: bool
    #: Sources whose last read failed during the current vacation.
    unreadable: list[Literal["teams", "calendar"]] = Field(default_factory=list)


class VacationSettingsUpdate(BaseModel):
    """The senders the urgent check judges more leniently, separated by commas or new lines."""

    vip_senders: str = Field(max_length=4000)
