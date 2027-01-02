"""Time-based one-time codes (RFC 6238, SHA-1, 30 seconds): what authenticator apps show."""

import base64
import hashlib
import hmac
import secrets
import struct
from urllib.parse import quote, urlencode

PERIOD = 30
DIGITS = 6


def new_secret() -> str:
    """160 random bits in Base32, the form authenticator apps take."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii")


def step_at(timestamp: float) -> int:
    """The number of the 30-second step that holds ``timestamp``."""
    return int(timestamp // PERIOD)


def code_for(secret: str, step: int, digits: int = DIGITS) -> str:
    """The code of one step (RFC 4226 truncation)."""
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(number % 10**digits).zfill(digits)


def matching_step(secret: str, code: str, timestamp: float, after_step: int | None = None) -> int | None:
    """The step ``code`` belongs to, looking one step back and ahead; none at or before ``after_step`` (no replay)."""
    now = step_at(timestamp)
    for step in (now, now - 1, now + 1):
        if after_step is not None and step <= after_step:
            continue
        if hmac.compare_digest(code_for(secret, step), code):
            return step
    return None


def provisioning_uri(secret: str, account: str, issuer: str = "Janus") -> str:
    """The ``otpauth://`` address an authenticator app reads from a QR code or a link."""
    label = quote(f"{issuer}:{account}")
    return f"otpauth://totp/{label}?{urlencode({'secret': secret, 'issuer': issuer})}"
