"""How many of Janus's suggestions wait for the user (the badges of the navigation)."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.services import suggestion_counts

router = APIRouter(prefix="/api/suggestions", tags=["suggestions"])


class SuggestionCounts(BaseModel):
    """Open suggestions by kind."""

    #: Tasks and events Janus would add or change.
    planner: int
    #: Repeated routines that could become a skill; 0 for a user who may not change skills.
    skills: int
    #: Changes to Janus's character.
    character: int
    #: Changes to wiki pages.
    wiki: int
    #: Entries of the knowledge graph that look like the same thing.
    knowledge: int


@router.get("/counts", response_model=SuggestionCounts)
def count_suggestions(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Returns how many suggestions of each kind await the user's review."""
    return suggestion_counts.counts(db, user)
