"""Which conversation a mail belongs to, and whether the user's own text asks for an answer.

A conversation is named by the first message of its thread: the first id in ``References``, else the id in
``In-Reply-To``, else the mail's own id. Outlook names the conversation itself. Mail stored before conversations were
kept has no key and stands alone.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

_MESSAGE_ID = re.compile(r"<[^<>\s]+>")
_KEY_LENGTH = 255
# Where the quoted part of a reply starts.
_QUOTE_STARTS = (
    re.compile(r"^>"),
    re.compile(r"^(On|Am) .{0,200}(wrote|schrieb).{0,10}:\s*$"),
    re.compile(r"^-{2,}\s?(Original Message|Ursprüngliche Nachricht)"),
    re.compile(r"^(From|Von):\s"),
)
OWN_TEXT_LENGTH = 200


def message_ids(value: str | None) -> list[str]:
    """The message ids a header names, in its order."""
    if not value:
        return []
    return _MESSAGE_ID.findall(value) or value.split()


def _normal(message_id: str) -> str:
    return message_id.strip().strip("<>").lower()[:_KEY_LENGTH]


def key(message_id: str | None, headers: Mapping[str, str], provider_conversation: str | None = None) -> str | None:
    """The conversation of a mail; ``None`` when the mail names neither a thread nor itself."""
    if provider_conversation:
        return f"graph:{provider_conversation}"[:_KEY_LENGTH]
    named = {name.lower(): value for name, value in headers.items()}
    thread = message_ids(named.get("references")) or message_ids(named.get("in-reply-to"))
    root = thread[0] if thread else (message_id or "")
    return _normal(root) or None


def referenced(headers: Mapping[str, str]) -> list[str]:
    """Every message id a mail answers or continues, as written in its headers."""
    named = {name.lower(): value for name, value in headers.items()}
    return [*message_ids(named.get("references")), *message_ids(named.get("in-reply-to"))]


def own_text(body: str) -> str:
    """The text the sender wrote themselves: everything before the quoted mail."""
    lines: list[str] = []
    for line in body.splitlines():
        if any(pattern.match(line.strip()) for pattern in _QUOTE_STARTS):
            break
        lines.append(line)
    return "\n".join(lines).strip()


def asks(body: str) -> bool:
    """Whether the sender's own text holds a question."""
    return "?" in own_text(body)


__all__ = ["OWN_TEXT_LENGTH", "asks", "key", "message_ids", "own_text", "referenced"]
