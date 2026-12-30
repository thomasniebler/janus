"""Tables of the history timeline, an optional page that only reads the chats (see ``services/history_timeline.py``)."""

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Integer, Text
from sqlalchemy.orm import backref, relationship

from janus import database
from janus.time_utils import utcnow


class HistoryTimelineSetting(database.Base):
    """Whether a user switched the history timeline on."""

    __tablename__ = "history_timeline_settings"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    enabled = Column(Boolean, nullable=False, default=False, server_default="0")
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class HistoryDecision(database.Base):
    """A decision the utility model noted in a conversation; ``message_id`` is the message it was made in."""

    __tablename__ = "history_decisions"
    __table_args__ = (Index("ix_history_decisions_user_time", "user_id", "decided_at"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    message_id = Column(Integer, nullable=False)
    text = Column(Text, nullable=False)
    decided_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    #: Declared here so that the chat's own model does not know the timeline: its rows go with the conversation.
    conversation = relationship("Conversation", backref=backref("history_decisions", cascade="all, delete-orphan"))


class HistoryScan(database.Base):
    """How far a conversation was read for decisions."""

    __tablename__ = "history_scans"

    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True)
    until_message_id = Column(Integer, nullable=False, default=0, server_default="0")
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    conversation = relationship("Conversation", backref=backref("history_scans", cascade="all, delete-orphan"))
