"""A user's Polar watch: its sign-in, and the sessions and nights read from it for the coaches."""

from sqlalchemy import Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint

from janus import database
from janus.time_utils import utcnow


class WatchConnection(database.Base):
    """The sign-in at Polar. ``credentials`` is Fernet-encrypted JSON with the access token."""

    __tablename__ = "watch_connections"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, unique=True)
    polar_user_id = Column(String(40), nullable=False)
    credentials = Column(Text, nullable=False)
    synced_at = Column(DateTime, nullable=True)
    nights_synced_at = Column(DateTime, nullable=True)
    #: When to read the watch next, and why it failed last time.
    sync_due_at = Column(DateTime, nullable=True)
    sync_error = Column(String(300), nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class WatchRun(database.Base):
    """One recorded session of any sport. ``day`` and ``started_at`` are the watch's local time."""

    __tablename__ = "watch_runs"
    __table_args__ = (UniqueConstraint("user_id", "polar_id", name="uq_watch_runs_polar_id"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    polar_id = Column(String(64), nullable=False)
    #: A key of ``services/watch_service.SPORTS``.
    sport = Column(String(20), nullable=False)
    day = Column(Date, nullable=False)
    started_at = Column(DateTime, nullable=False)
    seconds = Column(Integer, nullable=False)
    metres = Column(Float, nullable=True)
    #: Average heart rate in beats per minute.
    pulse = Column(Integer, nullable=True)
    #: The owner said that this session does not count.
    is_refused = Column(Boolean, default=False, server_default="0", nullable=False)


class WatchNight(database.Base):
    """One night, by the day it ended on: time asleep, Polar's sleep score (1 to 100) and the average heart rate."""

    __tablename__ = "watch_nights"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_watch_nights_day"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    day = Column(Date, nullable=False)
    minutes = Column(Integer, nullable=False)
    score = Column(Integer, nullable=True)
    pulse = Column(Integer, nullable=True)
