"""Puts a drafted mail into the Drafts folder of an IMAP mailbox, over a short-lived connection of its own.

The folder is the one the server marks with the Drafts flag (RFC 6154), else the first of the usual names that
exists. The message is appended with the Draft flag and never sent.
"""

from __future__ import annotations

from typing import Any

from imapclient import IMAPClient

from janus import models
from janus.mail import imap_service

_USUAL_NAMES = ("drafts", "draft", "entwürfe", "entwurf", "entwuerfe")


class NoDraftsFolder(ValueError):
    """The mailbox has no folder for drafts that Janus can recognise."""


def _name(raw: Any) -> str:
    return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)


def drafts_folder(folders: list[tuple[Any, Any, Any]]) -> str | None:
    """The Drafts folder among a server's folder list (flags, delimiter, name)."""
    for flags, _delimiter, name in folders:
        if any(_name(flag).lower() == "\\drafts" for flag in flags):
            return _name(name)
    for _flags, delimiter, name in folders:
        leaf = _name(name).split(_name(delimiter))[-1] if delimiter else _name(name)
        if leaf.lower() in _USUAL_NAMES:
            return _name(name)
    return None


def append(account: models.EmailAccount, message: bytes) -> str:
    """Store ``message`` as a draft; returns the folder it went into."""
    with IMAPClient(account.imap_server, port=account.imap_port, ssl=True, timeout=30) as client:
        imap_service.log_in(client, account)
        folder = drafts_folder(client.list_folders())
        if folder is None:
            raise NoDraftsFolder(f"{account.email} has no Drafts folder")
        client.append(folder, message, flags=[b"\\Draft"])
    return folder


__all__ = ["NoDraftsFolder", "append", "drafts_folder"]
