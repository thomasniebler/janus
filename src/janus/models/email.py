"""Mail: IMAP accounts, stored email records, classification rules and clarification requests."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from janus import database
from janus.models.enums import ClarificationStatus, ConfidenceLevel, MonitorStatus, Priority
from janus.time_utils import utcnow


class EmailAccount(database.Base):
    """Database model for an email account."""

    __tablename__ = "email_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name: Mapped[str | None] = mapped_column(String, unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String, unique=True, index=True)
    imap_server: Mapped[str | None] = mapped_column(String)
    imap_port: Mapped[int | None] = mapped_column(Integer, default=993)
    username: Mapped[str | None] = mapped_column(String)
    password: Mapped[str | None] = mapped_column(String)
    is_active: Mapped[bool | None] = mapped_column(Boolean, default=True)
    monitor_status: Mapped[MonitorStatus | None] = mapped_column(Enum(MonitorStatus), nullable=True)
    last_heartbeat: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str | None] = mapped_column(String, nullable=True)
    uid_validity: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    last_uid: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    # "password" (classic IMAP login) or "google"/"microsoft" (IMAP XOAUTH2 with a connected account).
    auth_type: Mapped[str] = mapped_column(String, default="password", server_default="password", nullable=False)
    connection_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("oauth_connections.id"), nullable=True)
    # Outlook (Graph) mailboxes: the newest receivedDateTime seen, as an ISO timestamp.
    sync_cursor: Mapped[str | None] = mapped_column(String, nullable=True)

    emails: Mapped[list["EmailRecord"]] = relationship("EmailRecord", back_populates="account")


class EmailRecord(database.Base):
    """Database model for a processed email."""

    __tablename__ = "emails"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("email_accounts.id"))
    message_id: Mapped[str | None] = mapped_column(String, index=True)
    imap_uid: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # Outlook (Graph) mail has no IMAP UID; the Graph message id is kept here.
    graph_message_id: Mapped[str | None] = mapped_column(String, nullable=True)
    subject: Mapped[str | None] = mapped_column(String)
    sender: Mapped[str | None] = mapped_column(String)
    received_at: Mapped[datetime | None] = mapped_column(DateTime, default=utcnow)
    snippet: Mapped[str | None] = mapped_column(String)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[Priority | None] = mapped_column(Enum(Priority), default=Priority.DIGEST)
    reasoning: Mapped[str | None] = mapped_column(String, nullable=True)
    classification_confidence: Mapped[ConfidenceLevel | None] = mapped_column(Enum(ConfidenceLevel), nullable=True)
    is_read: Mapped[bool | None] = mapped_column(Boolean, default=False)
    notified: Mapped[bool | None] = mapped_column(Boolean, default=False)
    #: Janus found that someone waits for the user's answer; cleared by a sent reply or a skip (``mail_cards``).
    needs_reply: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    #: When the user last chose the label themselves; such mail teaches the classifier (``mail/corrections.py``).
    corrected_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    #: Where Janus had put the mail before the user's first correction (``mail/correction_stats.py``).
    corrected_from: Mapped[Priority | None] = mapped_column(Enum(Priority), nullable=True)
    #: The conversation this mail belongs to (``mail/conversations.py``); mail stored before it was kept has none.
    conversation_key: Mapped[str | None] = mapped_column(String, nullable=True, index=True)

    account: Mapped["EmailAccount | None"] = relationship("EmailAccount", back_populates="emails")

    __table_args__ = (UniqueConstraint("account_id", "imap_uid", name="uq_email_account_uid"),)


class SentMail(database.Base):
    """A mail the user sent, read from the mailbox's Sent folder or written by Janus (``mail/sent.py``).

    Only what tells who waits for whom is kept: no body beyond the first characters of the user's own text.
    """

    __tablename__ = "sent_mails"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(Integer, ForeignKey("email_accounts.id"), nullable=False, index=True)
    message_id: Mapped[str] = mapped_column(String, nullable=False)
    conversation_key: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    recipients: Mapped[str] = mapped_column(String, default="", nullable=False)
    subject: Mapped[str] = mapped_column(String, default="", nullable=False)
    snippet: Mapped[str] = mapped_column(String, default="", nullable=False)
    sent_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    #: The user's own text holds a question, so an answer is expected.
    asks: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    #: The user no longer waits for an answer to this mail.
    settled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)

    __table_args__ = (UniqueConstraint("account_id", "message_id", name="uq_sent_mail_account_message"),)


class Rule(database.Base):
    """Database model for a prioritization rule."""

    __tablename__ = "rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name: Mapped[str | None] = mapped_column(String)
    pattern: Mapped[str | None] = mapped_column(String)  # Regex or keyword
    field: Mapped[str | None] = mapped_column(String)  # sender, subject, body
    priority: Mapped[Priority | None] = mapped_column(Enum(Priority), default=Priority.IMPORTANT)
    is_active: Mapped[bool | None] = mapped_column(Boolean, default=True)
    order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class EmailClarificationRequest(database.Base):
    """A reviewable clarification item created from manual email relabeling."""

    __tablename__ = "email_clarification_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    email_id: Mapped[int] = mapped_column(Integer, ForeignKey("emails.id"), nullable=False, index=True)
    applied_rule_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("rules.id"), nullable=True)
    previous_priority: Mapped[Priority] = mapped_column(Enum(Priority), nullable=False)
    requested_priority: Mapped[Priority] = mapped_column(Enum(Priority), nullable=False)
    suggested_rule_name: Mapped[str] = mapped_column(String, nullable=False)
    suggested_rule_pattern: Mapped[str] = mapped_column(String, nullable=False)
    suggested_rule_field: Mapped[str] = mapped_column(String, nullable=False)
    suggested_rule_priority: Mapped[Priority] = mapped_column(Enum(Priority), nullable=False)
    suggestion_confidence: Mapped[ConfidenceLevel] = mapped_column(Enum(ConfidenceLevel), nullable=False)
    suggestion_reason: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[ClarificationStatus] = mapped_column(
        Enum(ClarificationStatus), default=ClarificationStatus.PENDING, nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User")
    email = relationship("EmailRecord")
    applied_rule = relationship("Rule")
