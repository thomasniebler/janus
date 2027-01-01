"""The search field of the web app: one search over the user's stored mail, tasks and topics."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.schemas.search import SearchResult
from janus.services import find, search_terms

router = APIRouter(prefix="/api/search", tags=["search"])

#: The sources a person can open from a hit, all answered from the database without a model.
FIELD_SOURCES = ("mail", "tasks", "topics")


@router.get("", response_model=SearchResult)
def search(
    q: str = Query(max_length=200),
    limit: int = Query(find.DEFAULT_LIMIT, ge=1, le=find.MAX_LIMIT),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Returns what the user's own mail, tasks and topics hold for ``q``; nothing for a question without a word."""
    if not search_terms.terms(q):
        return {"hits": [], "searched": [], "not_searched": []}
    return find.find(db, user.id, q, FIELD_SOURCES, limit=limit)
