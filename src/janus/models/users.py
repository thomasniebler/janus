"""User accounts and their per-user notification and dashboard preferences."""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from janus import database
from janus.models.enums import BriefingEmailWindow, DashboardWidgetKey
from janus.time_utils import utcnow


class User(database.Base):
    """Database model for a system user."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str | None] = mapped_column(String, unique=True, index=True)
    hashed_password: Mapped[str | None] = mapped_column(String)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_login: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    session_generation: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    google_id: Mapped[str | None] = mapped_column(String, nullable=True, unique=True, index=True)
    ui_version: Mapped[str] = mapped_column(String, default="v4", server_default="v4", nullable=False)
    #: A ``TaskBackend`` value; ``None`` until the owner chose where their tasks live.
    task_backend: Mapped[str | None] = mapped_column(String(16), nullable=True)
    #: In how many different chats a request must recur before Janus suggests a skill for it; 0 is never.
    skill_suggestion_min_chats: Mapped[int] = mapped_column(Integer, default=5, server_default="5", nullable=False)
    #: True from the setup page until the first admin finished or left the first steps.
    first_run_pending: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)

    @property
    def google_linked(self) -> bool:
        """Returns True if a Google account is linked to this user."""
        return self.google_id is not None


class NotificationPreference(database.Base):
    """Database model for configurable notification behavior."""

    __tablename__ = "notification_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, unique=True, index=True)
    notify_important: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", nullable=False)
    notify_digest: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", nullable=False)
    daily_digest_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
    daily_digest_hour: Mapped[int] = mapped_column(Integer, default=16, server_default="16", nullable=False)
    daily_digest_minute: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    digest_lookback_hours: Mapped[int] = mapped_column(Integer, default=24, server_default="24", nullable=False)
    sender_allowlist: Mapped[str | None] = mapped_column(Text, nullable=True)
    sender_blocklist: Mapped[str | None] = mapped_column(Text, nullable=True)
    keyword_allowlist: Mapped[str | None] = mapped_column(Text, nullable=True)
    keyword_blocklist: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_daily_digest_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    #: Proactive secretary (waking hours in the Secretary definition's timezone; WhatsApp interrupt channel).
    secretary_active_start_hour: Mapped[int] = mapped_column(Integer, default=8, server_default="8", nullable=False)
    secretary_active_end_hour: Mapped[int] = mapped_column(Integer, default=21, server_default="21", nullable=False)
    secretary_whatsapp_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
    secretary_whatsapp_number: Mapped[str | None] = mapped_column(String, nullable=True)
    #: When the day's collected notes from the Secretary become one conversation (same timezone).
    secretary_notes_hour: Mapped[int] = mapped_column(Integer, default=17, server_default="17", nullable=False)
    #: Hash of the synced calendar and task content at the Secretary's last real run (change gate; not an API field).
    secretary_planner_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    #: Vacation mode: senders (names, addresses, ``@domain``) the urgent check judges more leniently.
    vacation_vip_senders: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User")


class DashboardWidgetPreference(database.Base):
    """Per-user dashboard widget visibility and collapse preferences."""

    __tablename__ = "dashboard_widget_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    widget_key = Column(
        Enum(
            DashboardWidgetKey,
            name="dashboardwidgetkey",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
        ),
        nullable=False,
        index=True,
    )
    is_visible: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", nullable=False)
    is_collapsed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
    prompt_override: Mapped[str | None] = mapped_column(Text, nullable=True)
    briefing_email_window = Column(
        Enum(
            BriefingEmailWindow,
            name="briefingemailwindow",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
        ),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, server_default=func.now(), nullable=False
    )

    user = relationship("User")

    __table_args__ = (UniqueConstraint("user_id", "widget_key", name="uq_dashboard_widget_preferences_user_widget"),)
