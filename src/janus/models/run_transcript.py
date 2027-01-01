"""What an unattended run said and did, line by line (``services/run_transcript.py``)."""

from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Index, Integer, String, Text

from janus import database
from janus.time_utils import utcnow


class RunTranscriptEntry(database.Base):
    """One line of a run's transcript: a text the model wrote, or a tool call with its answer.

    Written while the run works, for the owner to read; no model reads it back. ``task_id`` is the plan task of a
    trigger run or a background step.
    """

    __tablename__ = "run_transcript_entries"
    __table_args__ = (Index("ix_run_transcript_entries_user_task", "user_id", "task_id"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    task_id = Column(String, nullable=False)
    step_id = Column(String, nullable=False)
    #: Counts the times this step was begun: a retried run starts over.
    attempt = Column(Integer, nullable=False)
    #: ``text`` or ``tool``.
    kind = Column(String(8), nullable=False)
    text = Column(Text, nullable=True)
    #: The rest is set for ``tool`` only, capped and redacted like the tool calls of a chat.
    tool_name = Column(String, nullable=True)
    #: ``start``, ``end``, ``error`` or ``blocked`` (``services/tool_call_events.py``).
    phase = Column(String(16), nullable=True)
    args = Column(JSON, nullable=True)
    args_truncated = Column(Boolean, nullable=False, default=False)
    result_preview = Column(Text, nullable=True)
    result_truncated = Column(Boolean, nullable=False, default=False)
    duration_ms = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)
