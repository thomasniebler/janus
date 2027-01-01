"""Skill suggestions: skills Janus wrote for what the user keeps asking for (``services/skill_proposer.py``)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.services import skill_proposer

router = APIRouter(prefix="/api/skills/suggestions", tags=["skills"])


class SkillSuggestionResponse(BaseModel):
    """A written skill that waits for the user. Save it with ``POST /api/skills``, or ``PUT`` when it extends one."""

    id: int
    #: What the user wants done, in one line.
    goal: str
    name: str
    description: str
    #: What Janus would do from now on.
    summary: list[str]
    content: str
    #: The library skill this is a new version of, if any.
    extends_skill_id: int | None
    #: In how many different chats; each day of the main chat counts as one.
    chats: int
    last_asked_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SkillSuggestionSettings(BaseModel):
    """When Janus suggests a skill."""

    #: In how many different chats a request must recur; 0 is never.
    min_chats: Literal[0, 3, 5, 10]


@router.get("", response_model=list[SkillSuggestionResponse])
def list_suggestions(
    db: Session = Depends(database.get_db), user: models.User = Depends(security.get_current_user)
) -> list[models.SkillSuggestion]:
    """The suggestions that wait for the user, written by the nightly memory review; empty for non-admins."""
    return skill_proposer.open_suggestions(db, user)


@router.get("/settings", response_model=SkillSuggestionSettings)
def get_settings(user: models.User = Depends(security.get_current_user)) -> SkillSuggestionSettings:
    """The user's threshold."""
    return SkillSuggestionSettings.model_validate({"min_chats": user.skill_suggestion_min_chats})


@router.put("/settings", response_model=SkillSuggestionSettings)
def update_settings(
    payload: SkillSuggestionSettings,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> SkillSuggestionSettings:
    """Set the user's threshold. It also hides waiting suggestions that no longer reach it."""
    user.skill_suggestion_min_chats = payload.min_chats
    db.commit()
    return payload


@router.post("/{suggestion_id}/dismiss", status_code=status.HTTP_204_NO_CONTENT)
def dismiss_suggestion(
    suggestion_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
) -> Response:
    """Close a suggestion as not useful. Its requests are not looked at again."""
    if not skill_proposer.decide(db, user.id, suggestion_id, models.SkillSuggestionStatus.DISMISSED):
        raise HTTPException(status_code=404, detail="Suggestion not found")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
