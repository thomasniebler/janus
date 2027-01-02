"""Auth state: revoked sessions and OAuth flow state."""

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)

from janus import database
from janus.time_utils import utcnow


class RevokedSession(database.Base):
    """Server-side record of an invalidated JWT session."""

    __tablename__ = "revoked_sessions"

    id = Column(Integer, primary_key=True)
    session_id = Column(String, unique=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    reason = Column(String, nullable=False)
    revoked_at = Column(DateTime, default=utcnow, server_default=func.now(), nullable=False)
    expires_at = Column(DateTime, nullable=True)


class OAuthState(database.Base):
    """Short-lived CSRF state token for OAuth2 authorization flows."""

    __tablename__ = "oauth_states"

    id = Column(Integer, primary_key=True, index=True)
    state = Column(String, unique=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    code_verifier = Column(String, nullable=True)
    # Provider-specific flow state that must survive the redirect (Microsoft's MSAL auth-code flow).
    payload = Column(Text, nullable=True)
    mcp_server_id = Column(Integer, ForeignKey("mcp_servers.id", ondelete="CASCADE"), nullable=True, index=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class OAuthConnection(database.Base):
    """One user's connected Google or Microsoft account (the "Connect ..." buttons in Settings).

    ``credentials`` is Fernet-encrypted: a Google authorized-user JSON blob, or a serialized MSAL
    token cache for Microsoft. Calendar sources and mailboxes reference the connection instead of
    holding their own copies of the sign-in.
    """

    __tablename__ = "oauth_connections"
    __table_args__ = (UniqueConstraint("user_id", "provider", name="uq_oauth_connections_user_provider"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    provider = Column(String, nullable=False)  # "google" | "microsoft"
    account_email = Column(String, nullable=True)
    credentials = Column(Text, nullable=False)  # Encrypted at rest
    scopes = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class DeviceToken(database.Base):
    """A scoped, revocable token for a script or device: the action inbox, or adding tasks (see the spec).

    The plaintext is shown once at creation; only its SHA-256 and a short display prefix are stored.
    """

    __tablename__ = "device_tokens"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(80), nullable=False)
    token_hash = Column(String(64), unique=True, nullable=False)
    token_prefix = Column(String(12), nullable=False)
    #: What the token opens: ``inbox`` or ``tasks`` (``device_token_service``); never both.
    scope = Column(String(16), default="inbox", server_default="inbox", nullable=False)
    created_at = Column(DateTime, default=utcnow, server_default=func.now(), nullable=False)
    last_used_at = Column(DateTime, nullable=True)
    revoked_at = Column(DateTime, nullable=True)


class PushSubscription(database.Base):
    """A browser's Web Push subscription: where and with which keys to notify one device (see the spec).

    ``seen_keys`` is the JSON list of notice keys the device has been told about; ``None`` until the
    first check, which only records the baseline.
    """

    __tablename__ = "push_subscriptions"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(80), nullable=False)
    endpoint = Column(String(1000), unique=True, nullable=False)
    p256dh = Column(String(128), nullable=False)
    auth = Column(String(64), nullable=False)
    seen_keys = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow, server_default=func.now(), nullable=False)
    last_success_at = Column(DateTime, nullable=True)
    failure_count = Column(Integer, default=0, server_default="0", nullable=False)
    last_error = Column(String(200), nullable=True)
    #: JSON list of the occasions ``seen_keys`` covers; one that is switched on later starts with its own baseline.
    watched_occasions = Column(Text, default='["inbox"]', server_default='["inbox"]', nullable=False)
    #: JSON object: notice key -> how many reminders went out (``count``) and when it was last shown (``at``).
    reminders = Column(Text, default="{}", server_default="{}", nullable=False)


class LoginCode(database.Base):
    """A user's one-time login code: the second step after the password once ``confirmed_at`` is set."""

    __tablename__ = "login_codes"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, unique=True, index=True)
    secret = Column(Text, nullable=False)  # Encrypted at rest
    confirmed_at = Column(DateTime, nullable=True)
    #: The 30-second step of the last accepted code; a code is taken once.
    last_step = Column(Integer, nullable=True)
    #: JSON list of SHA-256 digests of the recovery codes that are still unused.
    recovery_hashes = Column(Text, default="[]", server_default="[]", nullable=False)
    created_at = Column(DateTime, default=utcnow, server_default=func.now(), nullable=False)


class PushPreferences(database.Base):
    """What a user's devices are notified about besides the action inbox, and when they stay quiet."""

    __tablename__ = "push_preferences"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, unique=True, index=True)
    replies = Column(Boolean, default=True, server_default="1", nullable=False)
    questions = Column(Boolean, default=True, server_default="1", nullable=False)
    tasks = Column(Boolean, default=True, server_default="1", nullable=False)
    mail = Column(Boolean, default=True, server_default="1", nullable=False)
    #: Remind of what still waits for the user.
    remind = Column(Boolean, default=True, server_default="1", nullable=False)
    #: Nothing is sent from the start hour to the end hour, on the user's clock; equal hours mean no quiet time.
    quiet_start_hour = Column(Integer, default=22, server_default="22", nullable=False)
    quiet_end_hour = Column(Integer, default=7, server_default="7", nullable=False)
    #: The most notifications of a day, on all channels together; ``0`` means no limit.
    daily_limit = Column(Integer, default=30, server_default="30", nullable=False)
    #: The day ``sent_count`` counts, on the user's clock.
    sent_day = Column(Date, nullable=True)
    sent_count = Column(Integer, default=0, server_default="0", nullable=False)


class HeldMessage(database.Base):
    """A message to the owner that the notification gate held back (quiet hours, or the day's limit)."""

    __tablename__ = "held_messages"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    #: Where it was meant to go: ``telegram`` or ``whatsapp``.
    channel = Column(String, nullable=False)
    #: The gate's kind of the message (``notification_gate.LEVELS``).
    kind = Column(String, nullable=False)
    #: ``quiet`` or ``limit``.
    reason = Column(String, nullable=False)
    #: What sent it, as the owner knows it (an automation's name).
    origin = Column(String, nullable=False, default="Janus", server_default="Janus")
    text = Column(Text, nullable=False)
    #: The conversation it waits in meanwhile; the id stays when that conversation is deleted.
    conversation_id = Column(Integer, nullable=True)
    #: When it went out with the gathered message; set at once where the channel sends none.
    released_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
