"""What a built-in trigger is made of: its seed values and the hooks around its run."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from janus import models
from janus.services.llm_reasoning import Effort


@dataclass(frozen=True)
class PreparedRun:
    """Context a built-in hands to its run, or a reason to skip the model call."""

    context: str | None = None
    skip_output: str | None = None
    state: dict[str, Any] = field(default_factory=dict)


Prepare = Callable[[Session, models.User, models.TriggerDefinition], PreparedRun]
Finalize = Callable[[Session, models.User, str, dict[str, Any]], None]


@dataclass(frozen=True)
class BuiltinTrigger:
    """Seed values and hooks for one built-in definition."""

    key: str
    name: str
    objective: str
    tool_ids: tuple[str, ...]
    kind: str
    schedule: dict[str, Any] | None = None
    event_type: str | None = None
    prepare: Prepare | None = None
    finalize: Finalize | None = None
    #: Whether the definition starts enabled; opt-in built-ins are seeded off.
    enabled: bool = True
    #: Reasoning level of its runs; ``None`` keeps the level of every trigger (``services/llm_reasoning.py``).
    effort: Effort | None = None
