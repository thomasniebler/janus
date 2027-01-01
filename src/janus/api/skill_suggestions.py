"""Skill suggestions from repeated tool routines in the user's chats (JAN-407)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.services import skill_proposer

router = APIRouter(prefix="/api/skills/suggestions", tags=["skills"])


class SkillSuggestionExtends(BaseModel):
    """A library skill that already covers part of the routine."""

    id: int
    name: str


class SkillSuggestionResponse(BaseModel):
    """A repeated tool routine the user could turn into a skill, or add to an existing one."""

    key: str
    tools: list[str]
    #: Per step of ``tools``: true where the step only sometimes belongs to the routine.
    optional: list[bool]
    turns: int
    #: In how many different chats; each day of the main chat counts as one.
    chats: int
    examples: list[str]
    #: Excerpts of what the user asked in those turns.
    requests: list[str]
    #: The model-written goal, once ``POST /intents`` has produced it.
    intent: str | None = None
    extends: SkillSuggestionExtends | None = None
    #: The goal to hand to ``POST /api/skills/design-assist``.
    brief: str


class SkillSuggestionDismiss(BaseModel):
    """Hide one suggestion for a while."""

    key: str = Field(min_length=1, max_length=32)


class SkillSuggestionIntents(BaseModel):
    """Intent lines by suggestion key."""

    intents: dict[str, str]


@router.get("", response_model=list[SkillSuggestionResponse])
def list_suggestions(
    db: Session = Depends(database.get_db), user: models.User = Depends(security.get_current_user)
) -> list[SkillSuggestionResponse]:
    """The user's current suggestions (computed on request, no model call; cached intents included)."""
    return [
        SkillSuggestionResponse(
            key=s.key,
            tools=list(s.tools),
            optional=list(s.optional),
            turns=s.turns,
            chats=s.chats,
            examples=s.examples,
            requests=s.requests,
            intent=s.intent,
            extends=SkillSuggestionExtends(id=s.extends.id, name=s.extends.name) if s.extends else None,
            brief=s.brief,
        )
        for s in skill_proposer.suggestions(db, user.id)
    ]


@router.post("/intents", response_model=SkillSuggestionIntents)
def generate_intents(
    db: Session = Depends(database.get_db), user: models.User = Depends(security.get_current_user)
) -> SkillSuggestionIntents:
    """Write the missing intent lines with one model call; without a model, only cached lines come back."""
    intents = skill_proposer.generate_intents(db, user.id)
    db.commit()
    return SkillSuggestionIntents(intents=intents)


@router.post("/dismiss", status_code=status.HTTP_204_NO_CONTENT)
def dismiss_suggestion(
    payload: SkillSuggestionDismiss,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> Response:
    """Hide a suggestion for 30 days."""
    skill_proposer.dismiss(db, user.id, payload.key)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
