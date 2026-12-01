"""Pydantic contracts for the remote A2A agent registry API (JAN-404)."""

from datetime import datetime

from pydantic import BaseModel, Field, SecretStr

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
    created_at: datetime
    updated_at: datetime


class A2APeerCreate(BaseModel):
    """Pair a peer and choose what it may read; an empty list shares nothing."""

    name: str = Field(min_length=1, max_length=80)
    allowed_tool_ids: list[str] = Field(default_factory=list, max_length=100)


class A2APeerUpdate(BaseModel):
    """Partial update of a peer; switching it off drops its live tokens."""

    name: str | None = Field(default=None, min_length=1, max_length=80)
    enabled: bool | None = None
    allowed_tool_ids: list[str] | None = Field(default=None, max_length=100)


class A2APeerResponse(BaseModel):
    """A paired peer without its secret."""

    id: int
    name: str
    enabled: bool
    secret_prefix: str
    allowed_tool_ids: list[str]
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


class A2ATokenRequest(BaseModel):
    """Trade a pairing secret for a bearer token (OAuth 2 ``client_credentials`` shape)."""

    grant_type: str = Field(default="client_credentials", pattern="^client_credentials$")
    client_secret: SecretStr = Field(min_length=1, max_length=MAX_TOKEN_CHARS)


class A2ATokenResponse(BaseModel):
    """A short-lived bearer token."""

    access_token: str
    token_type: str = "Bearer"
    expires_in: int
