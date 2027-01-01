"""Schemas for the connected Google and Microsoft accounts (Settings -> Connections)."""

from typing import Literal

from pydantic import BaseModel, Field


class ConnectionStatus(BaseModel):
    """One provider's state for the current user."""

    provider: Literal["google", "microsoft"]
    #: The operator has put the OAuth client in settings.toml / the environment.
    configured: bool
    connected: bool
    account_email: str | None = None
    #: The provider can back a mailbox at all (Outlook mail is not offered).
    mail_supported: bool = True
    #: The sign-in grants mailbox access, so it can back a mailbox on the Mail page.
    mail_ready: bool = False
    #: The provider can give access to the owner's files (Google Drive).
    files_supported: bool = False
    #: The sign-in grants that access.
    files_ready: bool = False
    #: Janus can change this provider's calendar events at all.
    calendar_write_supported: bool = False
    #: The sign-in allows it.
    calendar_write_ready: bool = False
    #: Redirect URIs to register with the provider (shown while not configured or on a mismatch).
    redirect_uris: list[str]
    #: The settings.toml keys that configure the provider.
    config_keys: list[str]


class PolarSetup(BaseModel):
    """Whether a coach can read a Polar watch on this server, and what the operator sets for it."""

    configured: bool
    redirect_uri: str
    config_keys: list[str]


class SignInOptions(BaseModel):
    """The ways to sign in that this server offers beside a password."""

    google: bool


class ConnectionsOverview(BaseModel):
    """Both providers' connection state, and whether the operator has set up Polar."""

    polar: PolarSetup
    google: ConnectionStatus
    microsoft: ConnectionStatus


class SyncResult(BaseModel):
    """Outcome of an on-demand planner sync."""

    synced_accounts: int
    errors: list[str]


class MailboxCreate(BaseModel):
    """Payload to add a mailbox on a connected account."""

    name: str | None = Field(default=None, max_length=100)
