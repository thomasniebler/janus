"""Pydantic contracts for the remote A2A agent registry API (JAN-404)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, SecretStr

AnswerTier = Literal["none", "existence", "pointer", "full"]
QuestionStatus = Literal["working", "awaiting_approval", "answered", "declined", "expired", "failed"]

MAX_TOKEN_CHARS = 8192


class A2AAgentCreate(BaseModel):
    """Register a remote agent by its base URL; the bearer token is write-only."""

    name: str = Field(min_length=1, max_length=80)
    base_url: str = Field(min_length=1, max_length=2048)
    token: SecretStr | None = Field(default=None, max_length=MAX_TOKEN_CHARS)
    #: Pairing secret from another Janus instance; Janus exchanges it for short-lived bearer tokens itself.
    pairing_secret: SecretStr | None = Field(default=None, max_length=MAX_TOKEN_CHARS)


class A2AAgentUpdate(BaseModel):
    """Partial update; a new base URL forgets the card and the token."""

    name: str | None = Field(default=None, min_length=1, max_length=80)
    base_url: str | None = Field(default=None, min_length=1, max_length=2048)
    enabled: bool | None = None
    token: SecretStr | None = Field(default=None, max_length=MAX_TOKEN_CHARS)
    clear_token: bool = False
    pairing_secret: SecretStr | None = Field(default=None, max_length=MAX_TOKEN_CHARS)
    clear_pairing_secret: bool = False


class A2AAgentSkill(BaseModel):
    """One skill the agent card advertises (untrusted, display only)."""

    name: str
    description: str


class A2AInbound(BaseModel):
    """Whether a paired remote agent may ask this instance too, over the connection this instance holds to it."""

    enabled: bool
    allowed_tool_ids: list[str] = Field(default_factory=list, max_length=100)
    #: Highest answer tier sent without the owner's approval.
    auto_tier: AnswerTier = "pointer"


class A2AAgentResponse(BaseModel):
    """A registered agent without its token."""

    id: int
    name: str
    base_url: str
    enabled: bool
    card_name: str | None = None
    card_description: str | None = None
    protocol_version: str | None = None
    skills: list[A2AAgentSkill] = []
    rpc_url: str | None = None
    token_configured: bool
    pairing_configured: bool = False
    last_error: str | None = None
    last_checked_at: datetime | None = None
    #: The agent holds a connection to this instance itself, so it has no address, card or credential here.
    connects_itself: bool = False
    #: What this agent may ask over the connection this instance holds to it (``None``: never allowed).
    inbound: A2AInbound | None = None
    #: The connection, whichever side holds it: whether it works now, when it last did, and why it does not.
    connected: bool = False
    connection_seen_at: datetime | None = None
    connection_error: str | None = None
    created_at: datetime
    updated_at: datetime


class A2APeerCreate(BaseModel):
    """Pair a peer and choose what it may read; an empty list shares nothing."""

    name: str = Field(min_length=1, max_length=80)
    allowed_tool_ids: list[str] = Field(default_factory=list, max_length=100)
    #: Highest answer tier sent without the owner's approval.
    auto_tier: AnswerTier = "pointer"


class A2APeerUpdate(BaseModel):
    """Partial update of a peer; switching it off drops its live tokens."""

    name: str | None = Field(default=None, min_length=1, max_length=80)
    enabled: bool | None = None
    allowed_tool_ids: list[str] | None = Field(default=None, max_length=100)
    auto_tier: AnswerTier | None = None


class A2APeerResponse(BaseModel):
    """A paired peer without its secret."""

    id: int
    name: str
    enabled: bool
    secret_prefix: str
    allowed_tool_ids: list[str]
    auto_tier: AnswerTier
    last_token_at: datetime | None = None
    last_request_at: datetime | None = None
    request_count: int
    created_at: datetime
    updated_at: datetime


class A2APeerSecretResponse(BaseModel):
    """A peer with its pairing secret, the only time the secret is shown."""

    peer: A2APeerResponse
    secret: str


class A2AShareableTool(BaseModel):
    """A tool a peer may be allowed to use."""

    id: str
    name: str
    #: ``False`` for a Google or Microsoft tool without a connected account; the UI does not show it.
    available: bool = True


class A2ATokenRequest(BaseModel):
    """Trade a pairing secret for a bearer token (OAuth 2 ``client_credentials`` shape)."""

    grant_type: str = Field(default="client_credentials", pattern="^client_credentials$")
    client_secret: SecretStr = Field(min_length=1, max_length=MAX_TOKEN_CHARS)


class A2ATokenResponse(BaseModel):
    """A short-lived bearer token."""

    access_token: str
    token_type: str = "Bearer"
    expires_in: int


class A2AConnectionUpdate(BaseModel):
    """What the connected instance reports about one question it collected."""

    id: str = Field(min_length=1, max_length=64)
    state: Literal["working", "awaiting-approval", "completed", "rejected", "failed"]
    text: str = Field(default="", max_length=20_000)


class A2AConnectionPoll(BaseModel):
    """One poll of a connected instance: its reports, and how long to wait for a question."""

    updates: list[A2AConnectionUpdate] = Field(default_factory=list, max_length=5)
    wait_seconds: int = Field(default=0, ge=0, le=20)


class A2APeerQuestionResponse(BaseModel):
    """A peer's question with what its run found and what was (or may be) sent back."""

    id: int
    peer_id: int
    peer_name: str
    question: str
    auto_tier: AnswerTier
    status: QuestionStatus
    has_context: bool | None = None
    pointer: str | None = None
    #: The text waiting for the owner's approval (only while ``status`` is ``awaiting_approval``).
    draft: str | None = None
    #: What was sent to the peer beyond the automatic tiers.
    answer: str | None = None
    #: Everything the peer has seen so far, exactly as it saw it.
    sent: str | None = None
    expires_at: datetime
    decided_at: datetime | None = None
    created_at: datetime


class A2APeerQuestionApprove(BaseModel):
    """Approve the draft as is, or send an edited answer instead."""

    answer: str | None = Field(default=None, max_length=20_000)


class A2APendingAnswerResponse(BaseModel):
    """A question to a remote agent whose answer Janus is still waiting for."""

    id: int
    agent_id: int
    prompt: str
    next_check_at: datetime
    give_up_at: datetime
    last_error: str | None = None
    created_at: datetime
