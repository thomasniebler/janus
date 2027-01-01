"""The transcript of an unattended run: what the model wrote and which tools it called, kept while it works.

:class:`TranscriptRecorder` observes the run's :class:`~janus.services.agent_loop.AgentLoop` and commits every line
at once, so the Runs tab can follow a run that is still going (``domain_changes`` tells the browser). Arguments and
answers are redacted and capped exactly like the tool calls of a chat (``tool_call_events``). Only the owner reads
a transcript; it never goes back to a model, unlike the step result in the plan state.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from janus import models
from janus.schemas.runtime_tasks import RunTranscript, RunTranscriptEntry
from janus.services import tool_call_events
from janus.services.agent_loop import ToolCallAction

logger = logging.getLogger("janus")

KIND_TEXT = "text"
KIND_TOOL = "tool"
TEXT_MAX_CHARS = 8_000
#: Lines kept per attempt; an automation without a tool-call limit could otherwise write forever.
MAX_ENTRIES = 300


class TranscriptRecorder:
    """Writes one attempt of one step, each line in a short session of its own.

    A transcript is a view of the run, never a part of it: when a line cannot be stored, recording stops for this
    attempt and the run goes on.
    """

    def __init__(self, db: Session, user_id: int, task_id: str, step_id: str) -> None:
        """Record on the database ``db`` is bound to, without ever using ``db`` itself."""
        self._bind = db.get_bind()
        self._owner = {"user_id": user_id, "task_id": task_id, "step_id": step_id}
        self._attempt: int | None = None
        self._written = 0
        self._stopped = False
        #: Call id -> row id and start time of the calls that still run.
        self._open: dict[str, tuple[int, float]] = {}

    def _write(self, work: Callable[[Session], None]) -> None:
        if self._stopped:
            return
        try:
            with Session(bind=self._bind, autoflush=False) as db:
                work(db)
                db.commit()
        except Exception:  # noqa: BLE001 - see the class docstring
            self._stopped = True
            logger.warning("The transcript of run %s ends early", self._owner["task_id"], exc_info=True)

    def _add(self, db: Session, **fields: Any) -> models.RunTranscriptEntry:
        entry = models.RunTranscriptEntry
        if self._attempt is None:
            last = db.scalar(select(func.max(entry.attempt)).filter_by(**self._owner))
            self._attempt = (last or 0) + 1
        row = entry(**self._owner, attempt=self._attempt, **fields)
        db.add(row)
        db.flush()
        self._written += 1
        return row

    def said(self, text: str) -> None:
        """Keep what the model wrote in one round."""
        text = text.strip()
        if text and self._written < MAX_ENTRIES:
            shown, _ = tool_call_events.truncate_text(text, TEXT_MAX_CHARS)
            self._write(lambda db: self._add(db, kind=KIND_TEXT, text=shown) and None)

    def tool_started(self, action: ToolCallAction) -> None:
        """Keep a call that is about to run."""
        if self._written >= MAX_ENTRIES:
            return
        args, cut = tool_call_events.preview_args(action.tool_input)

        def add(db: Session) -> None:
            row = self._add(
                db,
                kind=KIND_TOOL,
                tool_name=action.tool,
                phase=tool_call_events.PHASE_START,
                args=args,
                args_truncated=cut,
            )
            self._open[action.tool_call_id] = (row.id, time.monotonic())

        self._write(add)

    def tool_finished(self, action: ToolCallAction, output: Any, *, failed: bool = False) -> None:
        """Add the answer to its call."""
        opened = self._open.pop(action.tool_call_id, None)
        if opened is None:
            return
        row_id, started = opened
        text = tool_call_events.render_output(output)
        phase = tool_call_events.PHASE_ERROR if failed else tool_call_events.classify_result(action.tool, text)
        preview, cut = tool_call_events.truncate_text(text, tool_call_events.RESULT_PREVIEW_MAX_CHARS)

        def finish(db: Session) -> None:
            row = db.get(models.RunTranscriptEntry, row_id)
            if row is not None:
                row.phase, row.result_preview, row.result_truncated = phase, preview, cut
                row.duration_ms = max(int((time.monotonic() - started) * 1000), 0)

        self._write(finish)


def entries_for_user(db: Session, user_id: int, task_id: str) -> list[models.RunTranscriptEntry]:
    """The owner's transcript of one task, oldest line first."""
    entry = models.RunTranscriptEntry
    return list(db.scalars(select(entry).where(entry.user_id == user_id, entry.task_id == task_id).order_by(entry.id)))


def transcript_for_user(db: Session, user_id: int, task_id: str) -> RunTranscript:
    """The owner's transcript of one task as the API serves it."""
    entries = entries_for_user(db, user_id, task_id)
    return RunTranscript(entries=[RunTranscriptEntry.model_validate(entry) for entry in entries])


def prune(db: Session, before: datetime, limit: int) -> int:
    """Delete up to ``limit`` lines written before ``before`` and commit; returns how many."""
    entry = models.RunTranscriptEntry
    ids = db.scalars(select(entry.id).where(entry.created_at < before).limit(limit)).all()
    if ids:
        db.execute(delete(entry).where(entry.id.in_(ids)))
        db.commit()
    return len(ids)


def delete_all_for_user(db: Session, user_id: int) -> None:
    """Delete the user's transcripts (no commit)."""
    db.query(models.RunTranscriptEntry).filter(models.RunTranscriptEntry.user_id == user_id).delete(
        synchronize_session=False
    )


__all__ = [
    "KIND_TEXT",
    "KIND_TOOL",
    "MAX_ENTRIES",
    "TEXT_MAX_CHARS",
    "TranscriptRecorder",
    "delete_all_for_user",
    "entries_for_user",
    "prune",
    "transcript_for_user",
]
