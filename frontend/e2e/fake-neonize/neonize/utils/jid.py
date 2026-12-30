"""JID formatting."""

from types import SimpleNamespace
from typing import Any


def Jid2String(jid: Any) -> str:  # noqa: N802 - mirrors the real Neonize name
    """Return `user@server` for a JID-like object."""
    return f"{jid.User}@{jid.Server}"


def build_jid(phone_number: str, server: str = "s.whatsapp.net") -> Any:
    """Return a JID-like object for a user and server."""
    return SimpleNamespace(User=phone_number, Server=server)
