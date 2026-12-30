"""How many suggestions of Janus wait for the user, per kind: the numbers on the navigation's icons.

Only kinds without a count of their own; suggested automations, peer questions, coaches and chats have one.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from janus import models
from janus.services import skill_proposer, wiki_service


def counts(db: Session, user: models.User) -> dict[str, int]:
    """The user's open suggestions by kind. Skills are shared, so only an admin is asked about them."""

    def pending(row: type[Any], status: str) -> int:
        return db.scalar(select(func.count(row.id)).where(row.user_id == user.id, row.status == status)) or 0

    revision, page = models.WikiPageRevision, models.WikiPage
    wiki = select(func.count(revision.id)).join(page, page.id == revision.page_id)
    return {
        "planner": pending(models.PlannerSuggestion, models.PlannerSuggestionStatus.PENDING),
        "skills": len(skill_proposer.suggestions(db, user.id)) if user.is_admin else 0,
        "character": pending(models.CharacterStateProposal, "proposed"),
        "wiki": db.scalar(
            wiki.where(
                page.user_id == user.id,
                revision.kind == wiki_service.PROPOSED,
                revision.status == wiki_service.PENDING,
            )
        )
        or 0,
        "knowledge": pending(models.KnowledgeMergeSuggestion, models.KnowledgeMergeSuggestionStatus.PENDING.value),
    }
