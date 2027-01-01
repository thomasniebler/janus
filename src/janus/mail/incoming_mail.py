"""One fetched mail on its way from a mailbox to the database.

The mailbox monitors (`imap_service`, `graph_mail_service`) build an :class:`IncomingMail`; the processor, the rules
and the ``mail.received`` event read it. It is what was fetched, never a stored row.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from janus import time_utils

SNIPPET_LENGTH = 100
# The headers a later decision can use: mailing lists, automatic mail and the thread a message belongs to.
KEPT_HEADERS = (
    "List-Id",
    "List-Unsubscribe",
    "Precedence",
    "Auto-Submitted",
    "In-Reply-To",
    "References",
    "Reply-To",
)
_RULE_FIELDS = ("sender", "subject", "body", "snippet")


@dataclass(frozen=True, slots=True)
class MailAttachment:
    """One attachment part of a fetched mail."""

    filename: str | None
    mime_type: str | None
    data: bytes


@dataclass(frozen=True, slots=True)
class IncomingMail:
    """A fetched mail. ``uid`` is set by IMAP mailboxes, ``graph_message_id`` by Outlook ones."""

    account_id: int
    sender: str
    subject: str
    body: str
    received_at: datetime | None = None
    message_id: str | None = None
    uid: int | None = None
    graph_message_id: str | None = None
    sender_name: str = ""
    recipients: tuple[str, ...] = ()
    headers: Mapping[str, str] = field(default_factory=dict)
    attachments: tuple[MailAttachment, ...] = ()
    preview: str = ""
    #: The provider's own name for the conversation (Outlook); IMAP mail is threaded by its headers.
    provider_conversation: str | None = None

    @property
    def snippet(self) -> str:
        """The first characters of the text, or of the provider's preview when the mail has no text."""
        return (self.body or self.preview)[:SNIPPET_LENGTH].strip()

    @property
    def stable_key(self) -> str:
        """What tells this mail from every other one: its mailbox, then its Message-ID or its UID."""
        return f"{self.account_id}:{self.message_id or f'uid-{self.uid}'}"

    def rule_field(self, name: str) -> str:
        """The text a mail rule on ``name`` is matched against; empty for a field a rule cannot name."""
        if name not in _RULE_FIELDS:
            return ""
        value = getattr(self, name)
        return value if isinstance(value, str) else ""

    def summary(self) -> dict[str, Any]:
        """The fields the classifier and the log read; attachments and headers stay out."""
        return {
            "message_id": self.message_id,
            "account_id": self.account_id,
            "uid": self.uid,
            "sender": self.sender,
            "subject": self.subject,
            "snippet": self.snippet,
            "body": self.body,
            "received_at": self.received_at,
        }

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> IncomingMail:
        """Build a mail from loose fields, for a producer that has no mailbox message to parse.

        A time that cannot be read is dropped, so the processor files the mail under the time it arrived.
        """
        body = str(data.get("body") or "")
        return cls(
            account_id=int(data["account_id"]),
            sender=str(data.get("sender") or ""),
            subject=str(data.get("subject") or ""),
            body=body,
            received_at=_readable_time(data.get("received_at")),
            message_id=_optional_text(data.get("message_id")),
            uid=int(data["uid"]) if data.get("uid") is not None else None,
            graph_message_id=_optional_text(data.get("graph_message_id")),
            sender_name=str(data.get("sender_name") or ""),
            recipients=tuple(str(address) for address in data.get("recipients") or ()),
            headers=dict(data.get("headers") or {}),
            attachments=tuple(
                MailAttachment(
                    filename=part.get("filename"),
                    mime_type=part.get("mime_type"),
                    data=part.get("data") or b"",
                )
                for part in data.get("attachments") or ()
            ),
            preview="" if body else str(data.get("snippet") or ""),
        )


def _optional_text(value: object) -> str | None:
    return str(value) if value else None


def _readable_time(value: object) -> datetime | None:
    if not isinstance(value, datetime | str):
        return None
    try:
        return time_utils.normalize_timestamp(value)
    except ValueError:
        return None
