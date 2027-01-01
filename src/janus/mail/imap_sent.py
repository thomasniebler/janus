"""Reads the Sent folder of an IMAP mailbox over a short-lived connection of its own.

The account's monitor connection idles on the inbox and cannot be shared. The folder is the one the server marks
with the Sent flag (RFC 6154), else the first of the usual names that exists; it is opened read-only.
"""

from __future__ import annotations

import email
from datetime import datetime
from email import utils as email_utils
from typing import Any

from imapclient import IMAPClient

from janus import models
from janus.mail import imap_service
from janus.mail.incoming_mail import KEPT_HEADERS
from janus.mail.sent import SentItem
from janus.time_utils import normalize_timestamp

MAX_MESSAGES = 100
_USUAL_NAMES = (
    "sent",
    "sent items",
    "sent messages",
    "sent mail",
    "gesendet",
    "gesendete elemente",
    "gesendete objekte",
)


def _name(raw: Any) -> str:
    return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)


def sent_folder(folders: list[tuple[Any, Any, Any]]) -> str | None:
    """The Sent folder among a server's folder list (flags, delimiter, name)."""
    for flags, _delimiter, name in folders:
        if any(_name(flag).lower() == "\\sent" for flag in flags):
            return _name(name)
    for _flags, delimiter, name in folders:
        leaf = _name(name).split(_name(delimiter))[-1] if delimiter else _name(name)
        if leaf.lower() in _USUAL_NAMES:
            return _name(name)
    return None


def _sent_at(message: email.message.Message, internal_date: datetime | None) -> datetime | None:
    try:
        stamp = email_utils.parsedate_to_datetime(imap_service._header(message, "Date"))
    except (TypeError, ValueError):
        stamp = None
    stamp = stamp or internal_date
    return normalize_timestamp(stamp)


def item(raw: bytes, internal_date: datetime | None, monitor: imap_service.IMAPMonitor) -> SentItem | None:
    """One fetched message of the Sent folder; ``None`` without a Message-ID or a time."""
    message = email.message_from_bytes(raw)
    message_id = imap_service._header(message, "Message-ID")
    sent_at = _sent_at(message, internal_date)
    if not message_id or sent_at is None:
        return None
    recipients = email_utils.getaddresses([imap_service._header(message, "To"), imap_service._header(message, "Cc")])
    return SentItem(
        message_id=message_id,
        sent_at=sent_at,
        subject=imap_service._header(message, "Subject"),
        body=monitor._extract_body(message),
        recipients=tuple(address for _, address in recipients if address),
        headers={name: imap_service._header(message, name) for name in KEPT_HEADERS if message.get(name) is not None},
    )


_ID_ONLY = b"BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)]"
_ID_ANSWER = b"BODY[HEADER.FIELDS (MESSAGE-ID)]"


def _unknown(client: IMAPClient, uids: list[int], known: frozenset[str]) -> list[int]:
    """The messages whose id is not stored yet, so that a mail is downloaded once."""
    if not known or not uids:
        return uids
    headers = client.fetch(uids, [_ID_ONLY])
    return [
        uid
        for uid in uids
        if imap_service._header(email.message_from_bytes(headers.get(uid, {}).get(_ID_ANSWER) or b""), "Message-ID")
        not in known
    ]


def fetch_sent(account: models.EmailAccount, since: datetime, known: frozenset[str] = frozenset()) -> list[SentItem]:
    """The newest ``MAX_MESSAGES`` mails sent since the day of ``since`` that are not ``known``.

    Empty without a Sent folder.
    """
    monitor = imap_service.IMAPMonitor(account)
    with IMAPClient(account.imap_server, port=account.imap_port, ssl=True, timeout=30) as client:
        imap_service.log_in(client, account)
        folder = sent_folder(client.list_folders())
        if folder is None:
            return []
        client.select_folder(folder, readonly=True)
        uids = _unknown(client, sorted(client.search(["SINCE", since.date()]))[-MAX_MESSAGES:], known)
        if not uids:
            return []
        fetched = client.fetch(uids, [b"BODY.PEEK[]", b"INTERNALDATE"])
    items = [
        item(data[b"BODY[]"], data.get(b"INTERNALDATE"), monitor) for data in fetched.values() if data.get(b"BODY[]")
    ]
    return [found for found in items if found is not None]


__all__ = ["fetch_sent", "item", "sent_folder"]
