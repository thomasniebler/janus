"""Mailboxes backed by a connected Google or Microsoft account.

Gmail speaks IMAP with an OAuth access token instead of a password, so these
mailboxes run through the same monitor, UID tracking and classification as a custom IMAP
account. This module creates them, hands the monitor a fresh access token at login, and hands
``EmailSender`` what it needs to send from them (a Gmail token for SMTP, a Graph client for Outlook).
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from janus import database, models
from janus.connectors.microsoft_graph import MicrosoftGraphClient
from janus.services import google_client, microsoft_connect_service, oauth_connection_service
from janus.services.oauth_connection_service import ConnectionUnusableError

IMAP_PRESETS = {
    oauth_connection_service.GOOGLE: ("imap.gmail.com", 993, "Gmail"),
    # Outlook is read over Graph (``graph_mail_service``); the server and port are placeholders.
    oauth_connection_service.MICROSOFT: ("graph.microsoft.com", 443, "Outlook"),
}
MAIL_SCOPES = {
    oauth_connection_service.GOOGLE: google_client.MAIL_SCOPE,
    oauth_connection_service.MICROSOFT: microsoft_connect_service.MAIL_SCOPE,
}


class MailboxError(Exception):
    """A mailbox could not be created; the message is safe to show the user."""


def create_mailbox(db: Session, user_id: int, provider: str, name: str | None = None) -> models.EmailAccount:
    """Creates the user's mailbox on their connected ``provider`` account and commits.

    Raises:
        MailboxError: If the provider is not connected, the sign-in does not grant mailbox
            access (reconnect to grant it), or the address already has a mailbox.
    """
    if provider not in IMAP_PRESETS:
        raise MailboxError("Unknown provider.")
    connection = oauth_connection_service.get_connection(db, user_id, provider)
    if connection is None:
        raise MailboxError(f"Connect {provider.title()} first.")
    if MAIL_SCOPES[provider] not in (connection.scopes or []):
        raise MailboxError(f"The {provider.title()} sign-in does not include mail access. Reconnect it.")
    address = connection.account_email
    if not address:
        raise MailboxError(f"{provider.title()} did not report the account's address. Reconnect it.")
    server, port, label = IMAP_PRESETS[provider]
    chosen_name = (name or "").strip() or f"{label} ({address})"
    orphan = (
        db.query(models.EmailAccount)
        .filter(
            models.EmailAccount.user_id == user_id,
            models.EmailAccount.email == address,
            models.EmailAccount.auth_type == provider,
            models.EmailAccount.connection_id.is_(None),
        )
        .first()
    )
    if orphan is not None:
        # Disconnecting keeps the mailbox and its mail; connecting again takes it back.
        orphan.connection_id = connection.id
        orphan.is_active = True
        db.commit()
        db.refresh(orphan)
        _start_monitor(orphan)
        return orphan
    taken = db.query(models.EmailAccount).filter(
        (models.EmailAccount.email == address) | (models.EmailAccount.name == chosen_name)
    )
    if taken.first() is not None:
        raise MailboxError("A mailbox with this address or name already exists.")
    account = models.EmailAccount(
        user_id=user_id,
        name=chosen_name,
        email=address,
        imap_server=server,
        imap_port=port,
        username=address,
        password=None,
        auth_type=provider,
        connection_id=connection.id,
        is_active=True,
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    _start_monitor(account)
    return account


def _start_monitor(account: models.EmailAccount) -> None:
    """Starts the mailbox's monitor right away, so a new mailbox needs no restart."""
    from janus.workers.email import start_mailbox_worker

    start_mailbox_worker(account)


def _connection(db: Session, account: models.EmailAccount) -> models.OAuthConnection:
    """Returns the connected account behind an OAuth mailbox, or raises ``ConnectionUnusableError``."""
    connection = (
        db.query(models.OAuthConnection).filter(models.OAuthConnection.id == account.connection_id).first()
        if account.connection_id
        else None
    )
    if connection is None:
        raise ConnectionUnusableError(f"{account.auth_type.title()} is disconnected. Reconnect it in Settings.")
    return connection


def google_mail_token(db: Session, account: models.EmailAccount) -> str:
    """Returns a fresh Gmail access token, good for both IMAP and SMTP.

    Raises:
        ConnectionUnusableError: If the connection is gone or its sign-in expired.
    """
    return str(oauth_connection_service.google_credentials(db, _connection(db, account)).token)


def microsoft_send_client(db: Session, account: models.EmailAccount) -> MicrosoftGraphClient:
    """Returns a Graph client that may send mail from the account's Outlook mailbox.

    Raises:
        ConnectionUnusableError: If the connection is gone, expired, or was never allowed to send.
    """
    token = microsoft_connect_service.mail_send_token(db, _connection(db, account))
    return MicrosoftGraphClient(lambda: token)


def imap_access_token(account: models.EmailAccount) -> str:
    """Returns a fresh IMAP access token for an OAuth mailbox, on a session of its own.

    Called from monitor threads, which have no request session.

    Raises:
        ConnectionUnusableError: If the connection is gone or its sign-in expired.
    """
    with database.SessionLocal() as db:
        if account.auth_type != oauth_connection_service.GOOGLE:
            _connection(db, account)
            raise ConnectionUnusableError("Outlook mailboxes are read over Graph, not IMAP.")
        return google_mail_token(db, account)
