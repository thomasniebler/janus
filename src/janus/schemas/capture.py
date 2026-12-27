"""Schemas for quick capture."""

from __future__ import annotations

from pydantic import BaseModel, Field


class TaskCapture(BaseModel):
    """Text with one task per line, ``title | day``; the day is optional."""

    text: str = Field(min_length=1, max_length=4000)


class TaskCaptureResult(BaseModel):
    """What was added. ``summary`` has one task per line, with the date Janus understood, ready to show."""

    created: int
    summary: str
