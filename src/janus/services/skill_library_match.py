"""Match tool routines against the skill library, and record which routines a skill came from.

Skill suggestions (:mod:`janus.services.skill_proposer`) ask, for each repeated tool routine, whether a
library skill already covers it or covers part of it. A skill that was drafted or extended from a
suggestion records those routines (``agent_skills.source_routines``) and is matched by them only. A skill
without recorded routines (hand-written or imported) is matched by its text naming the tools in order, as
whole words.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from janus import models

#: The shortest stretch of a routine that counts as covering part of it.
MIN_STRETCH = 2
#: A skill remembers at most this many source routines, the latest kept.
MAX_RECORDED_ROUTINES = 10


@dataclass(frozen=True)
class SkillRef:
    """A library skill a suggestion would extend."""

    id: int
    name: str


def contains(longer: tuple[str, ...], shorter: tuple[str, ...]) -> bool:
    """Whether ``shorter`` occurs as a contiguous run in ``longer``."""
    return any(longer[i : i + len(shorter)] == shorter for i in range(len(longer) - len(shorter) + 1))


def _tool_pattern(tool: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![\w.-]){re.escape(tool)}(?![\w-])")


def _mentions_in_order(text: str, tools: tuple[str, ...]) -> bool:
    position = 0
    for tool in tools:
        found = _tool_pattern(tool).search(text, position)
        if found is None:
            return False
        position = found.end()
    return True


@dataclass(frozen=True)
class LibrarySkill:
    """A library skill as matching sees it."""

    id: int
    name: str
    text: str
    #: Routines recorded when the skill was drafted or extended from a suggestion; ``()`` when none.
    routines: tuple[tuple[str, ...], ...]

    def names(self, tools: tuple[str, ...]) -> bool:
        """Whether the skill covers ``tools``: by recorded routine if it has any, else by naming them in order."""
        if self.routines:
            return any(contains(routine, tools) for routine in self.routines)
        return _mentions_in_order(self.text, tools)


def match(skills: list[LibrarySkill], tools: tuple[str, ...]) -> tuple[bool, SkillRef | None]:
    """``(covered, skill to extend)``: the skill covering the longest stretch of the routine, in order."""
    best: tuple[int, SkillRef] | None = None
    for skill in skills:
        if skill.names(tools):
            return True, None
        for length in range(len(tools) - 1, MIN_STRETCH - 1, -1):
            if best is not None and best[0] >= length:
                break
            if any(skill.names(tools[s : s + length]) for s in range(len(tools) - length + 1)):
                best = (length, SkillRef(id=skill.id, name=skill.name))
                break
    return False, best[1] if best else None


def record_source(skill: models.AgentSkill, tools: list[str]) -> None:
    """Remember that ``skill`` was drafted or extended from the routine ``tools``.

    Recorded routines replace the text match for this skill, so a drafted skill keeps covering its routine
    however its text names the tools. A routine already contained in a recorded one adds nothing; recorded
    routines contained in the new one are replaced by it.
    """
    new = tuple(tools)
    routines = [tuple(routine) for routine in (skill.source_routines or [])]
    if any(contains(routine, new) for routine in routines):
        return
    kept = [routine for routine in routines if not contains(new, routine)]
    skill.source_routines = [list(routine) for routine in [*kept, new][-MAX_RECORDED_ROUTINES:]]


def _routines_of(skill: models.AgentSkill) -> tuple[tuple[str, ...], ...]:
    stored = skill.source_routines if isinstance(skill.source_routines, list) else []
    return tuple(tuple(map(str, routine)) for routine in stored if isinstance(routine, list) and len(routine) >= 2)


def library(db: Session) -> list[LibrarySkill]:
    """Every library skill, ready for :func:`match`."""
    return [
        LibrarySkill(skill.id, skill.name, f"{skill.description}\n{skill.content}", _routines_of(skill))
        for skill in db.scalars(select(models.AgentSkill))
    ]


__all__ = ["MAX_RECORDED_ROUTINES", "LibrarySkill", "SkillRef", "contains", "library", "match", "record_source"]
