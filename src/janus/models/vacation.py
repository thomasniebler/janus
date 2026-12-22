"""Vacation mode: the periods an owner is away, and what is held for the digest on their return."""

from sqlalchemy import JSON, Column, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint

from janus import database
from janus.time_utils import utcnow


class VacationPeriod(database.Base):
    """One vacation: first and last day away, and how far collecting it has come.

    ``starts_at``/``ends_at`` (naive UTC, end exclusive) are derived from the dates in ``timezone``; ending
    early moves ``ends_at``. ``status`` is ``proposed`` (found in the calendar, waiting for the owner),
    ``confirmed``, ``dismissed``, ``cancelled``, or ``delivered`` (the digest was handed over).
    """

    __tablename__ = "vacation_periods"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    status = Column(String(20), nullable=False, index=True)
    source = Column(String(20), default="manual", server_default="manual", nullable=False)
    #: The calendar event a proposal came from (outside text).
    title = Column(String(200), nullable=True)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    timezone = Column(String(64), default="UTC", server_default="UTC", nullable=False)
    starts_at = Column(DateTime, nullable=False)
    ends_at = Column(DateTime, nullable=False)
    #: Collection state: when each source was last read, how far, and why it failed.
    teams_checked_at = Column(DateTime, nullable=True)
    teams_read_until = Column(DateTime, nullable=True)
    teams_error = Column(String(300), nullable=True)
    calendar_checked_at = Column(DateTime, nullable=True)
    #: ``{planner account id: {event id: [summary, start, end, location]}}`` at the last read; changes are diffed.
    calendar_snapshot = Column(JSON, nullable=True)
    calendar_error = Column(String(300), nullable=True)
    #: The urgent check has judged everything up to these ids.
    watched_email_id = Column(Integer, default=0, server_default="0", nullable=False)
    watched_item_id = Column(Integer, default=0, server_default="0", nullable=False)
    watch_queued_at = Column(DateTime, nullable=True)
    digest_requested_at = Column(DateTime, nullable=True)
    digest_queued_at = Column(DateTime, nullable=True)
    delivered_at = Column(DateTime, nullable=True)
    digest_conversation_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class VacationItem(database.Base):
    """One thing held during a vacation that is stored nowhere else.

    ``source`` is ``teams`` (a chat message), ``calendar`` (a changed event), ``janus`` (an alert another
    trigger wanted to send), or ``alert`` (an urgent WhatsApp message; ``sent_at`` is empty until it went out).
    Mail is not copied: it stays in ``emails``.
    """

    __tablename__ = "vacation_items"
    __table_args__ = (UniqueConstraint("period_id", "source", "external_id", name="uq_vacation_items_external"),)

    id = Column(Integer, primary_key=True)
    period_id = Column(Integer, ForeignKey("vacation_periods.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    source = Column(String(20), nullable=False)
    external_id = Column(String(500), nullable=True)
    #: Where it came from: the chat, the calendar account, or the trigger.
    origin = Column(String(200), nullable=True)
    sender = Column(String(200), nullable=True)
    text = Column(Text, nullable=False)
    occurred_at = Column(DateTime, nullable=False)
    sent_at = Column(DateTime, nullable=True)
    #: The run an urgent alert belongs to; a queued alert uses up the run's allowance too.
    trigger_id = Column(String, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
