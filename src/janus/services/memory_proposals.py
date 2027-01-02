"""Changes to memory that wait for the user's word: an entry Janus is unsure about, and a merge of facts.

A proposal is a fact row with status ``proposed``, so no prompt, search or tool sees it. The memory review writes
them: ``memory_learning`` when it cannot tell a fact from a one-off, and its merge step for facts that overlap
(``proposed_from`` names those). ``answer`` applies the user's word. A merge turned down stays as ``declined``, so
the same facts are not offered again; an entry turned down is deleted.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from janus import models, time_utils
from janus.services import knowledge_index
from janus.services.memory_service import MemoryFactNotFoundError, MemoryService, _escape_like

#: Proposals listed at once, the oldest first.
OPEN_AT_ONCE = 20
#: Entries Janus may ask about from one night; more than that is guessing turned into work for the user.
ASKED_PER_RUN = 5

_FACT = models.AgentMemoryFact
_PROPOSED = models.AgentMemoryStatus.PROPOSED
_ACTIVE = models.AgentMemoryStatus.ACTIVE


@dataclass
class Proposal:
    """One open proposal: ``fact`` is what would be remembered, ``replaces`` the facts a merge would archive."""

    fact: models.AgentMemoryFact
    replaces: list[models.AgentMemoryFact] = field(default_factory=list)

    @property
    def kind(self) -> str:
        """``merge`` or ``fact``."""
        return "merge" if self.fact.proposed_from else "fact"


def source_ids(fact: models.AgentMemoryFact) -> list[int]:
    """The ids of the facts a proposed merge would replace; empty for any other row."""
    try:
        ids = json.loads(fact.proposed_from or "[]")
    except ValueError:
        return []
    return [value for value in ids if isinstance(value, int)] if isinstance(ids, list) else []


def _key(ids: Iterable[int]) -> str:
    return json.dumps(sorted(set(ids)))


def _rows(db: Session, user_id: int, status: models.AgentMemoryStatus) -> list[models.AgentMemoryFact]:
    return list(
        db.scalars(select(_FACT).where(_FACT.user_id == user_id, _FACT.status == status).order_by(_FACT.id)).all()
    )


def _still_active(db: Session, user_id: int, ids: Sequence[int]) -> list[models.AgentMemoryFact]:
    if not ids:
        return []
    return list(
        db.scalars(
            select(_FACT).where(_FACT.user_id == user_id, _FACT.status == _ACTIVE, _FACT.id.in_(ids)).order_by(_FACT.id)
        ).all()
    )


def open_proposals(db: Session, user_id: int, limit: int = OPEN_AT_ONCE) -> list[Proposal]:
    """The proposals that wait for an answer, the oldest first; a merge whose facts are gone is left out."""
    found: list[Proposal] = []
    for row in _rows(db, user_id, _PROPOSED):
        if len(found) == limit:
            break
        if not row.proposed_from:
            found.append(Proposal(row))
            continue
        replaces = _still_active(db, user_id, source_ids(row))
        if len(replaces) >= 2:
            found.append(Proposal(row, replaces))
    return found


def open_questions(db: Session, user_id: int) -> list[models.AgentMemoryFact]:
    """The entries Janus is unsure about, the oldest first."""
    return [row for row in _rows(db, user_id, _PROPOSED) if not row.proposed_from]


def suggest_fact(
    db: Session, *, user_id: int, summary: str, detail: str | None, quote: str, conversation_id: int | None
) -> bool:
    """Ask the user whether to remember an entry; ``False`` when it is known or asked about already. Flushes."""
    cleaned = " ".join(summary.split())
    known = db.scalar(
        select(_FACT.id).where(
            _FACT.user_id == user_id,
            _FACT.status.in_([_ACTIVE, _PROPOSED]),
            _FACT.summary.ilike(_escape_like(cleaned), escape="\\"),
        )
    )
    if not cleaned or known is not None:
        return False
    db.add(
        _FACT(
            user_id=user_id,
            summary=cleaned,
            detail=detail.strip() if isinstance(detail, str) and detail.strip() else None,
            source=models.AgentMemorySource.AGENT,
            status=_PROPOSED,
            source_conversation_id=conversation_id,
            evidence_quote=quote,
        )
    )
    db.flush()
    return True


def waiting(db: Session, user_id: int) -> tuple[set[int], set[str]]:
    """Facts an open merge would replace, and the groups of facts that were offered before (open or declined)."""
    taken: set[int] = set()
    offered: set[str] = set()
    for status in (_PROPOSED, models.AgentMemoryStatus.DECLINED):
        for row in _rows(db, user_id, status):
            ids = source_ids(row)
            if not ids:
                continue
            offered.add(_key(ids))
            if status == _PROPOSED:
                taken.update(ids)
    return taken, offered


def propose_merge(
    db: Session, user_id: int, sources: Sequence[models.AgentMemoryFact], merged: models.AgentMemoryFact
) -> bool:
    """Make ``merged`` (not yet added) a proposal to replace ``sources``; ``False`` when that was offered before."""
    _taken, offered = waiting(db, user_id)
    key = _key(fact.id for fact in sources)
    if key in offered:
        return False
    merged.status = _PROPOSED
    merged.proposed_from = key
    db.add(merged)
    db.flush()
    return True


def answer(
    db: Session, user_id: int, fact_id: int, *, accept: bool, summary: str | None = None
) -> models.AgentMemoryFact | None:
    """Apply the user's word to a proposal; returns the fact now remembered, or ``None``. Commits.

    ``summary`` is the user's own wording for what is remembered.
    """
    row = db.scalar(select(_FACT).where(_FACT.id == fact_id, _FACT.user_id == user_id, _FACT.status == _PROPOSED))
    if row is None:
        raise MemoryFactNotFoundError("memory proposal not found")
    now = time_utils.utcnow()
    if accept and summary is not None and summary.strip():
        row.summary = " ".join(summary.split())
    if not row.proposed_from:
        if not accept:
            db.delete(row)
            db.commit()
            return None
        row.status = _ACTIVE
        MemoryService._mark_confirmed_by_user(row, now)  # noqa: SLF001 - the user's own confirmation
        row.screened_at = row.updated_at = row.last_accessed_at = now
    else:
        replaces = _still_active(db, user_id, source_ids(row))
        if not accept or len(replaces) < 2:
            row.status = models.AgentMemoryStatus.DECLINED
            row.updated_at = now
            db.commit()
            return None
        for source in replaces:
            source.status = models.AgentMemoryStatus.ARCHIVED
            source.compacted_into_id = row.id
            source.updated_at = now
        row.status = _ACTIVE
        row.updated_at = row.last_accessed_at = now
    db.commit()
    knowledge_index.embed_owner(db, knowledge_index.FACT, row.id)
    db.refresh(row)
    return row
