"""The one-time login code: enrolment, the check at sign-in, recovery codes, switching it off.

A confirmed row makes the code the second step of every password sign-in of its user. Google sign-in, device
tokens and running sessions are not touched.
"""

import base64
import hashlib
import io
import json
import secrets
import time
from dataclasses import dataclass

from sqlalchemy.orm import Session

from janus import event_logger, models, security
from janus.services import auth_service, totp
from janus.time_utils import utcnow

RECOVERY_CODES = 8
_RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no 0/o, 1/i/l


#: The 401 detail a client shows its code field for.
CODE_REQUIRED = "login_code_required"
_ACTION = "login_code"


@dataclass(frozen=True)
class Refusal:
    """Why the second step did not pass, in the words and status the API answers with."""

    status_code: int
    detail: str


class AlreadyOn(Exception):
    """The user already signs in with a code; it has to be switched off before a new one is set up."""


class NotStarted(Exception):
    """There is no enrolment waiting for its first code."""


@dataclass(frozen=True)
class Enrolment:
    """What the user needs to add Janus to an authenticator app."""

    secret: str
    uri: str
    qr: str | None


def _row(db: Session, user_id: int) -> models.LoginCode | None:
    return db.query(models.LoginCode).filter(models.LoginCode.user_id == user_id).first()


def _digest(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def _normalised(code: str) -> str:
    return "".join(code.split()).replace("-", "").lower()


def _qr(uri: str) -> str | None:
    """The address as a PNG data URI; none where the optional QR library is not installed."""
    try:
        import segno
    except ImportError:
        return None
    buffer = io.BytesIO()
    segno.make_qr(uri).save(buffer, kind="png", scale=5, border=2)
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def is_on(db: Session, user_id: int) -> bool:
    """Whether a sign-in with this user's password also needs a code."""
    row = _row(db, user_id)
    return row is not None and row.confirmed_at is not None


def recovery_codes_left(db: Session, user_id: int) -> int:
    """How many unused recovery codes the user still has."""
    row = _row(db, user_id)
    return len(json.loads(row.recovery_hashes)) if row is not None and row.confirmed_at is not None else 0


def start(db: Session, user: models.User) -> Enrolment:
    """Make a new secret that waits for its first code; an earlier unconfirmed one is replaced."""
    row = _row(db, user.id)
    if row is not None and row.confirmed_at is not None:
        raise AlreadyOn
    secret = totp.new_secret()
    if row is None:
        row = models.LoginCode(user_id=user.id)
        db.add(row)
    row.secret = security.security_service.encrypt(secret)
    row.last_step = None
    row.recovery_hashes = "[]"
    db.commit()
    uri = totp.provisioning_uri(secret, user.username or "")
    return Enrolment(secret=secret, uri=uri, qr=_qr(uri))


def confirm(db: Session, user: models.User, code: str, now: float | None = None) -> list[str] | None:
    """Switch the code on with the first code from the app; answers the recovery codes, shown this once."""
    row = _row(db, user.id)
    if row is None or row.confirmed_at is not None:
        raise NotStarted
    step = totp.matching_step(security.security_service.decrypt(row.secret), _normalised(code), now or time.time())
    if step is None:
        return None
    recovery = ["".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(10)) for _ in range(RECOVERY_CODES)]
    row.confirmed_at = utcnow()
    row.last_step = step
    row.recovery_hashes = json.dumps([_digest(item) for item in recovery])
    db.commit()
    return [f"{item[:5]}-{item[5:]}" for item in recovery]


def check(db: Session, user: models.User, code: str, now: float | None = None) -> bool:
    """Take a code from the app (once per 30 seconds) or an unused recovery code (once ever)."""
    row = _row(db, user.id)
    if row is None or row.confirmed_at is None:
        return False
    given = _normalised(code)
    step = totp.matching_step(
        security.security_service.decrypt(row.secret), given, now or time.time(), after_step=row.last_step
    )
    if step is not None:
        row.last_step = step
        db.commit()
        return True
    left = json.loads(row.recovery_hashes)
    digest = _digest(given)
    if digest in left:
        left.remove(digest)
        row.recovery_hashes = json.dumps(left)
        db.commit()
        return True
    return False


def second_step(db: Session, user: models.User, code: str | None, client_ip: str | None) -> Refusal | None:
    """The step after the right password: nothing without a code set up, else a refusal until a code fits.

    Wrong codes count against the same kind of limit as wrong passwords, per address and per user.
    """
    if not is_on(db, user.id):
        return None
    if not code:
        return Refusal(401, CODE_REQUIRED)
    limit = auth_service.check_failed_attempt_rate_limit(_ACTION, client_ip, user.username)
    if limit.limited:
        auth_service.log_auth_throttle(_ACTION, client_ip, user.username, limit.retry_after_seconds)
        return Refusal(429, "Too many failed attempts.")
    if not check(db, user, code):
        auth_service.record_failed_attempt(_ACTION, client_ip, user.username, "invalid_code")
        return Refusal(401, "That code is not right. Codes change every 30 seconds.")
    auth_service.reset_failed_attempts(_ACTION, client_ip, user.username)
    return None


def switch_off(db: Session, user_id: int) -> bool:
    """Remove the user's code; sign-in needs only the password again. Answers whether there was one."""
    removed = db.query(models.LoginCode).filter(models.LoginCode.user_id == user_id).delete()
    db.commit()
    return bool(removed)


def delete_all_for_user(db: Session, user_id: int) -> None:
    """Remove the row with its user (no commit), for account deletion."""
    db.query(models.LoginCode).filter(models.LoginCode.user_id == user_id).delete()


def log_change(user: models.User, what: str) -> None:
    """Note in the event log that the user's second step was switched on or off."""
    event_logger.log(models.EventType.INFO, "Auth", f"Login code {what}.", {"username": user.username or ""})
