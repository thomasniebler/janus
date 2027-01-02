"""What a coach is: the four parts every coach has, named once.

A coach keeps a plan, asks about each day, judges each week and may shorten the next one. A
:class:`CoachDefinition` says how one kind of coach fills these parts; the ``coach_*`` modules read it instead
of assuming a training plan. A new kind of coach is one more definition in :data:`DEFINITIONS`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from janus import models

SLEEP = "sleep"
STRESS = "stress"


@dataclass(frozen=True)
class CoachDefinition:
    """One kind of coach.

    **Plan source**: where the plan may live and what it counts. **Evening question**: what is asked about a
    day. **Weekly verdict**: what else the week is judged by, and the limits it starts with. **Allowed
    changes**: what the coach may change by itself, and what it may take from a watch.
    """

    kind: str
    label: str
    # Plan source
    sources: tuple[str, ...] = ("sheet", "weekly")
    default_unit: str = "min"
    # Evening question
    unit_title: str = "How did it go today?"
    #: Asked instead when a watch already filled in the amount.
    measured_title: str = "How did it feel?"
    asks_effort: bool = True
    #: Whether a day can report complaints; they hold the plan back until the owner says they are gone.
    asks_complaints: bool = True
    hold_title: str = "Are the complaints gone?"
    # Weekly verdict
    week_title: str = "How was your week?"
    #: What the last day of a week also asks: any of ``sleep`` and ``stress``.
    week_asks: tuple[str, ...] = (SLEEP, STRESS)
    #: The limits of the traffic light a coach of this kind starts with (``coach_rules.DEFAULT_RULES`` names them).
    default_rules: dict[str, int] = field(
        default_factory=lambda: {"min_done_percent": 70, "max_hard": 2, "yellow_cut": 20, "red_cut": 50}
    )
    # Allowed changes
    #: Whether a verdict may shorten the next week at all; the owner's ``may_shorten`` then says who applies it.
    can_shorten: bool = True
    #: The sports of a watch that may count towards the plan; none means the watch is never offered.
    watch_sports: tuple[str, ...] = ()

    def title(self, question: str, *, measured: bool = False) -> str:
        """The headline of an open question of kind ``unit``, ``hold`` or ``week``."""
        if question == "hold":
            return self.hold_title
        if question == "week":
            return self.week_title
        return self.measured_title if measured else self.unit_title


#: Endurance and strength training: effort, complaints, sleep and stress all matter, and a watch can report.
TRAINING = CoachDefinition(
    kind="training",
    label="Training",
    watch_sports=("running", "trail_running", "walking", "cycling", "swimming", "strength", "other"),
)

DEFINITIONS: dict[str, CoachDefinition] = {TRAINING.kind: TRAINING}
DEFAULT_KIND = TRAINING.kind


def of(coach: models.Coach) -> CoachDefinition:
    """The definition a coach follows; a kind this version no longer knows is treated as training."""
    return DEFINITIONS.get(coach.kind or DEFAULT_KIND, TRAINING)
