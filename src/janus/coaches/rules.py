"""The limits of a coach, as plain arithmetic: the traffic light of a week and how far the next one is shortened.

No model is involved. A coach may only ever reduce: :func:`shortened` never returns more than it was given.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

GREEN = "green"
YELLOW = "yellow"
RED = "red"
UNKNOWN = "unknown"

AS_PLANNED = "as_planned"
SHORTER = "shorter"
DROPPED = "dropped"

#: The limits a coach starts with, and the range each may be set to.
DEFAULT_RULES: dict[str, int] = {"min_done_percent": 70, "max_hard": 2, "yellow_cut": 20, "red_cut": 50}
RULE_RANGES: dict[str, tuple[int, int]] = {
    "min_done_percent": (30, 100),
    "max_hard": (1, 7),
    "yellow_cut": (0, 50),
    "red_cut": (10, 100),
}
#: Shortened amounts are rounded down to this step (minutes, usually); small ones stay exact.
ROUND_TO = 5


@dataclass(frozen=True)
class DayFacts:
    """One planned or reported day of a week. ``actual`` is ``None`` when nothing was reported."""

    planned: float
    actual: float | None = None
    effort: str | None = None


@dataclass(frozen=True)
class Verdict:
    """The light, why, and by how many percent the next week is shortened."""

    light: str
    reasons: tuple[str, ...]
    cut_percent: int


def rules_of(stored: dict[str, Any] | None, defaults: dict[str, int] | None = None) -> dict[str, int]:
    """The stored rules over the defaults (those of the coach's kind, when given), each kept inside its range."""
    merged = {**DEFAULT_RULES, **(defaults or {})}
    for name, (low, high) in RULE_RANGES.items():
        value = (stored or {}).get(name)
        if isinstance(value, int) and not isinstance(value, bool):
            merged[name] = min(high, max(low, value))
    return merged


def assess(
    days: Sequence[DayFacts],
    *,
    on_hold: bool = False,
    sleep: str | None = None,
    stress: str | None = None,
    rules: dict[str, int] | None = None,
) -> Verdict:
    """Judge one week.

    Complaints that are not over (``on_hold``) make it red. Too little done, too many hard units, or bad sleep
    together with high stress make it yellow. Days nobody reported are not held against the owner: the share of
    what was done is only judged over reported days, and a week without any report has no light.
    """
    limits = rules or DEFAULT_RULES
    if on_hold:
        return Verdict(RED, ("complaints",), limits["red_cut"])
    reported = [day for day in days if day.actual is not None]
    reasons = []
    planned = sum(day.planned for day in reported)
    if planned and sum(day.actual or 0 for day in reported) * 100 < planned * limits["min_done_percent"]:
        reasons.append("little_done")
    if sum(day.effort == "hard" for day in reported) > limits["max_hard"]:
        reasons.append("many_hard")
    if sleep == "bad" and stress == "high":
        reasons.append("tired")
    if reasons:
        return Verdict(YELLOW, tuple(reasons), limits["yellow_cut"])
    if not reported:
        return Verdict(UNKNOWN, (), 0)
    return Verdict(GREEN, (), 0)


def shortened(amount: float, cut_percent: int) -> float:
    """``amount`` cut by ``cut_percent``, rounded down to :data:`ROUND_TO`; never more than ``amount``."""
    cut = min(100, max(0, cut_percent))
    if cut == 0:
        return amount
    value = amount * (100 - cut) / 100
    rounded = math.floor(value / ROUND_TO) * ROUND_TO if amount >= 2 * ROUND_TO else math.floor(value * 10) / 10
    return min(amount, float(rounded))


def fewer_units(units: int, cut_percent: int) -> int:
    """A weekly number of units, cut by at least one but never below one (unless everything is cut)."""
    if cut_percent <= 0 or units <= 0:
        return units
    if cut_percent >= 100:
        return 0
    return max(1, min(units - 1, math.floor(units * (100 - cut_percent) / 100)))
