"""Search in the mail Janus has stored, for the mail tools and the one search over everything."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import or_
from sqlalchemy.orm import Session

from janus import models
from janus.services import search_terms
from janus.services.email_service import EmailService

BODY_CANDIDATES = 250


def received(row: models.EmailRecord) -> datetime:
    """When the email arrived, comparable for every row (an unknown time sorts last)."""
    return row.received_at.replace(tzinfo=None) if row.received_at else datetime.min


def matched_terms(row: models.EmailRecord, terms: list[str]) -> int:
    """How many of the query's words the stored email holds, in any of their forms."""
    text = " ".join(part or "" for part in (row.subject, row.sender, row.snippet, row.body))
    return sum(search_terms.matches(term, text) for term in terms)


def search(
    db: Session,
    user_id: int,
    query: str,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = 10,
    *,
    body_candidates: int = BODY_CANDIDATES,
) -> list[models.EmailRecord]:
    """Search the user's stored mail: the emails with the most of the query's words first, then the newest.

    An email counts when it holds at least half of the words, each in any of its forms
    (:mod:`janus.services.search_terms`), so one word the mail does not use no longer hides it.
    Subject, sender, and snippet matches run in SQL. Body-only matches are checked against a bounded
    set of the most recent candidate emails, which avoids an unbounded full-body scan.
    """
    stmt = EmailService(db).query_emails_for_user(user_id)
    if start is not None:
        stmt = stmt.filter(models.EmailRecord.received_at >= start)
    if end is not None:
        stmt = stmt.filter(models.EmailRecord.received_at < end)
    ordered_stmt = stmt.order_by(models.EmailRecord.received_at.desc())
    terms = search_terms.terms(query)
    if not terms:
        return ordered_stmt.limit(limit).all()

    record = models.EmailRecord
    in_metadata = or_(
        *(
            column.ilike(pattern, escape="\\")
            for term in terms
            for pattern in search_terms.like_patterns(term)
            for column in (record.subject, record.sender, record.snippet)
        )
    )
    candidate_limit = max(limit, body_candidates)
    candidates = {row.id: row for row in ordered_stmt.filter(in_metadata).limit(candidate_limit).all()}
    candidates.update({row.id: row for row in ordered_stmt.limit(candidate_limit).all()})
    needed = (len(terms) + 1) // 2
    scored = [(score, row) for row in candidates.values() if (score := matched_terms(row, terms)) >= needed]
    scored.sort(key=lambda hit: (hit[0], received(hit[1]), hit[1].id), reverse=True)
    return [row for _score, row in scored[:limit]]


__all__ = ["BODY_CANDIDATES", "matched_terms", "received", "search"]
