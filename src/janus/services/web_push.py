"""Web Push delivery: message encryption (RFC 8291), VAPID (RFC 8292), and the HTTP send.

A browser hands Janus a *subscription*: an endpoint URL at its vendor's push service and two keys.
To notify the device, Janus encrypts a small JSON payload to those keys and POSTs it to the endpoint,
signed with this installation's VAPID key. The push service relays the ciphertext; it cannot read it.

Fences:

* The endpoint comes from the client, so it is a URL Janus is asked to call. Only ``https`` URLs at
  the known push services are accepted (:func:`validate_endpoint`), and redirects are never followed.
* The VAPID private key is created on first use next to the Fernet key, readable by the owner only.
"""

from __future__ import annotations

import base64
import json
import os
import struct
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import jwt
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from janus import runtime
from janus.config import settings

#: The push services browsers subscribe at (Apple, Google, Mozilla, Microsoft).
ALLOWED_ENDPOINT_HOSTS: tuple[str, ...] = (
    ".push.apple.com",
    "fcm.googleapis.com",
    ".push.services.mozilla.com",
    ".notify.windows.com",
)
MAX_ENDPOINT_CHARS = 1000
#: A push service accepts at most 4096 bytes; the encryption adds 103, and some services allow less.
MAX_PAYLOAD_BYTES = 3000
RECORD_SIZE = 4096
#: How long the push service keeps a message for a device that is offline.
TTL_SECONDS = 24 * 60 * 60
VAPID_TOKEN_SECONDS = 12 * 60 * 60
SEND_TIMEOUT_SECONDS = 10.0
VAPID_KEY_FILE_NAME = ".janus_vapid_key"
_PROJECT_URL = "https://github.com/thomasniebler/janus"

_vapid_lock = threading.Lock()
_vapid_key: ec.EllipticCurvePrivateKey | None = None


class WebPushError(ValueError):
    """A subscription Janus will not use: a bad endpoint or malformed keys."""


@dataclass(frozen=True)
class PushResult:
    """What became of one send."""

    ok: bool
    #: The push service says the subscription no longer exists (HTTP 404 or 410): delete it.
    gone: bool = False
    #: A short reason for a failed send, without the endpoint (it is a capability URL).
    error: str | None = None


def b64url_encode(data: bytes) -> str:
    """Return unpadded URL-safe base64."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def b64url_decode(text: str) -> bytes:
    """Decode URL-safe base64 with or without padding; raises :class:`WebPushError` for anything else."""
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (ValueError, TypeError) as error:
        raise WebPushError("not base64url") from error


def validate_endpoint(endpoint: str) -> str:
    """Return ``endpoint`` when it is an ``https`` URL at a known push service; else raise."""
    if not endpoint or len(endpoint) > MAX_ENDPOINT_CHARS:
        raise WebPushError("the push endpoint is missing or too long")
    try:
        parts = urlsplit(endpoint)
        port = parts.port
    except ValueError as error:
        raise WebPushError("the push endpoint is not a URL") from error
    host = (parts.hostname or "").lower()
    # An entry with a leading dot allows its subdomains; any other is one exact host.
    allowed = any(host.endswith(entry) if entry.startswith(".") else host == entry for entry in ALLOWED_ENDPOINT_HOSTS)
    if parts.scheme != "https" or port not in (None, 443) or parts.username or parts.password or not allowed:
        raise WebPushError("the push endpoint is not at a known push service")
    return endpoint


def validate_keys(p256dh: str, auth: str) -> None:
    """Check the subscription's public key and auth secret have the shapes RFC 8291 fixes."""
    public = b64url_decode(p256dh)
    try:
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), public)
    except ValueError as error:
        raise WebPushError("the subscription's public key is not a P-256 point") from error
    if len(public) != 65 or len(b64url_decode(auth)) != 16:
        raise WebPushError("the subscription's keys have the wrong length")


def _vapid_key_path() -> Path:
    return Path(settings.fernet_key_path).with_name(VAPID_KEY_FILE_NAME)


def vapid_private_key() -> ec.EllipticCurvePrivateKey:
    """Return this installation's VAPID key, creating it (mode 0600) on first use."""
    global _vapid_key  # noqa: PLW0603 - one key per process, loaded once
    with _vapid_lock:
        if _vapid_key is None:
            runtime.prepare_runtime_paths()
            path = _vapid_key_path()
            if path.exists():
                loaded = serialization.load_pem_private_key(path.read_bytes(), password=None)
                if not isinstance(loaded, ec.EllipticCurvePrivateKey):
                    raise RuntimeError(f"{path} does not hold an elliptic-curve key")
                _vapid_key = loaded
            else:
                _vapid_key = ec.generate_private_key(ec.SECP256R1())
                pem = _vapid_key.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                )
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "wb") as handle:
                    handle.write(pem)
        return _vapid_key


def reset_vapid_key_cache() -> None:
    """Forget the loaded key (tests point ``fernet_key_path`` at a new directory)."""
    global _vapid_key  # noqa: PLW0603
    with _vapid_lock:
        _vapid_key = None


def _public_bytes(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def vapid_public_key() -> str:
    """Return the key a browser passes as ``applicationServerKey`` (base64url, uncompressed point)."""
    return b64url_encode(_public_bytes(vapid_private_key()))


def vapid_subject() -> str:
    """Return the contact a push service may use: this instance's ``https`` URL, else the project's."""
    base = settings.base_url.rstrip("/")
    return base if base.startswith("https://") else _PROJECT_URL


def _hkdf(salt: bytes, key_material: bytes, info: bytes, length: int) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(key_material)


def encrypt(
    payload: bytes,
    p256dh: str,
    auth: str,
    *,
    sender_key: ec.EllipticCurvePrivateKey | None = None,
    salt: bytes | None = None,
) -> bytes:
    """Return the ``aes128gcm`` body (RFC 8188 header and one record) for a subscription (RFC 8291).

    ``sender_key`` and ``salt`` are fresh per message; tests pass fixed ones.
    """
    if len(payload) > MAX_PAYLOAD_BYTES:
        raise WebPushError("the push payload is too large")
    validate_keys(p256dh, auth)
    receiver_public = b64url_decode(p256dh)
    auth_secret = b64url_decode(auth)
    sender_key = sender_key or ec.generate_private_key(ec.SECP256R1())
    salt = salt or os.urandom(16)
    sender_public = _public_bytes(sender_key)

    shared = sender_key.exchange(
        ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), receiver_public)
    )
    key_material = _hkdf(auth_secret, shared, b"WebPush: info\x00" + receiver_public + sender_public, 32)
    content_key = _hkdf(salt, key_material, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, key_material, b"Content-Encoding: nonce\x00", 12)
    # 0x02 marks the last (here: only) record.
    ciphertext = AESGCM(content_key).encrypt(nonce, payload + b"\x02", None)
    header = salt + struct.pack("!IB", RECORD_SIZE, len(sender_public)) + sender_public
    return header + ciphertext


def vapid_authorization(endpoint: str, *, now: float | None = None) -> str:
    """Return the ``Authorization`` header value that identifies this installation to the push service."""
    parts = urlsplit(endpoint)
    claims = {
        "aud": f"{parts.scheme}://{parts.netloc}",
        "exp": int(now if now is not None else time.time()) + VAPID_TOKEN_SECONDS,
        "sub": vapid_subject(),
    }
    token = jwt.encode(claims, vapid_private_key(), algorithm="ES256")
    return f"vapid t={token}, k={vapid_public_key()}"


def send(
    endpoint: str, p256dh: str, auth: str, message: dict[str, Any], *, client: httpx.Client | None = None
) -> PushResult:
    """Encrypt ``message`` as JSON and deliver it to one subscription; never raises for a failed delivery."""
    try:
        validate_endpoint(endpoint)
        body = encrypt(json.dumps(message, ensure_ascii=False).encode(), p256dh, auth)
    except WebPushError as error:
        return PushResult(ok=False, gone=True, error=str(error))
    headers = {
        "Authorization": vapid_authorization(endpoint),
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        "TTL": str(TTL_SECONDS),
        "Urgency": "normal",
    }
    try:
        if client is not None:
            response = client.post(endpoint, content=body, headers=headers)
        else:
            with httpx.Client(timeout=SEND_TIMEOUT_SECONDS, follow_redirects=False) as own:
                response = own.post(endpoint, content=body, headers=headers)
    except httpx.HTTPError as error:
        return PushResult(ok=False, error=type(error).__name__)
    if response.status_code in (404, 410):
        return PushResult(ok=False, gone=True, error=f"HTTP {response.status_code}")
    if not 200 <= response.status_code < 300:
        return PushResult(ok=False, error=f"HTTP {response.status_code}")
    return PushResult(ok=True)


__all__ = [
    "ALLOWED_ENDPOINT_HOSTS",
    "MAX_PAYLOAD_BYTES",
    "PushResult",
    "WebPushError",
    "b64url_decode",
    "b64url_encode",
    "encrypt",
    "reset_vapid_key_cache",
    "send",
    "validate_endpoint",
    "validate_keys",
    "vapid_authorization",
    "vapid_public_key",
    "vapid_subject",
]
