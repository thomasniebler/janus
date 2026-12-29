"""Shows the user which knowledge passages the prompt-injection detector flags, and where.

Detections are not stored: the detector runs whenever a tool reads a passage,
so this runs the same detector over the stored passages, one batch at a time.
The result is for the user's eyes only. No agent tool may return it, and the
web page keeps it out of the page outline Janus can read.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from janus import models, prompt_injection
from janus.services.knowledge_retrieval import source_ref

#: Passages checked per request (about 2 ms each).
BATCH_SIZE = 300


@dataclass(frozen=True)
class FlaggedPassage:
    """One flagged passage, split around the words that match."""

    chunk_id: int
    source: dict
    rules: list[str]
    before: str
    match: str
    after: str


@dataclass(frozen=True)
class FlaggedPage:
    """The flagged passages of one batch, and where the next batch starts."""

    passages: list[FlaggedPassage]
    checked: int
    total: int
    next_before: int | None


def _visible(text: str) -> str:
    """``text`` with invisible, bidi and control characters spelled out, so nothing in it hides or reorders."""
    return "".join(
        f"‹U+{ord(char):04X}›" if char not in "\n\t" and unicodedata.category(char) in {"Cc", "Cf"} else char
        for char in text.replace("\r\n", "\n")
    )


def flagged_page(db: Session, user_id: int, *, before: int | None = None, limit: int = BATCH_SIZE) -> FlaggedPage:
    """Check the next ``limit`` of the user's searchable passages below chunk id ``before``, newest first."""
    chunk, source = models.KnowledgeChunk, models.KnowledgeSource
    searchable = (
        select(chunk, source)
        .join(source, source.id == chunk.source_id)
        .where(chunk.user_id == user_id, source.status == models.KnowledgeSourceStatus.READY.value)
    )
    total = db.scalar(searchable.with_only_columns(func.count(chunk.id))) or 0
    if before is not None:
        searchable = searchable.where(chunk.id < before)
    rows = db.execute(searchable.order_by(chunk.id.desc()).limit(limit + 1)).all()
    batch = rows[:limit]
    passages = []
    for row, origin in batch:
        scan = prompt_injection.scan_output([origin.title or "", row.text])
        if not scan.suspected:
            continue
        start, end = prompt_injection.locate_match(row.text, scan) or (0, 0)
        reference = source_ref(origin)
        passages.append(
            FlaggedPassage(
                chunk_id=row.id,
                source={**reference, "title": _visible(reference["title"] or "")},
                rules=list(scan.rules),
                before=_visible(row.text[:start]),
                match=_visible(row.text[start:end]),
                after=_visible(row.text[end:]),
            )
        )
    more = len(rows) > limit
    return FlaggedPage(passages, checked=len(batch), total=total, next_before=batch[-1][0].id if more else None)
