"""Polar AccessLink: the sign-in, and the training sessions and nights a Polar watch recorded.

Only what a coach uses leaves this module: no route, no heart-rate curve, no calories. Errors carry a message that is
safe to show the owner.

See https://www.polar.com/accesslink-api/.
"""

from __future__ import annotations

import logging
import re
import secrets
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from urllib.parse import urlencode

import httpx

from janus import config

logger = logging.getLogger(__name__)

AUTHORIZE_URL = "https://flow.polar.com/oauth2/authorization"
TOKEN_URL = "https://polarremote.com/v2/oauth2/token"
API_URL = "https://www.polaraccesslink.com/v3"
SCOPE = "accesslink.read_all"
_TIMEOUT = 20.0
_DURATION = re.compile(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?")


class PolarError(RuntimeError):
    """Polar refused or could not be reached; the message is safe to show the owner."""


@dataclass(frozen=True)
class PolarSignIn:
    """The result of a sign-in. Polar's tokens stay valid until they are revoked."""

    access_token: str
    user_id: str


@dataclass(frozen=True)
class PolarExercise:
    """One training session. ``started_at`` is the watch's local time, without a zone."""

    id: str
    sport: str
    started_at: datetime
    seconds: int
    metres: float | None
    pulse: int | None


@dataclass(frozen=True)
class PolarNight:
    """One night, by the day it ended on. ``score`` is Polar's sleep score, 1 to 100."""

    day: date
    minutes: int
    score: int | None
    pulse: int | None


def is_configured() -> bool:
    """Whether the operator has set up a Polar client."""
    return bool(config.settings.polar_client_id.strip() and config.settings.polar_client_secret.strip())


def _fake_base_url() -> str:
    return (config.settings.polar_api_base_url or "").strip().rstrip("/")


def authorize_url(state: str, redirect_uri: str) -> str:
    """Polar's consent screen."""
    query = {
        "response_type": "code",
        "client_id": config.settings.polar_client_id.strip(),
        "redirect_uri": redirect_uri,
        "scope": SCOPE,
        "state": state,
    }
    return f"{AUTHORIZE_URL}?{urlencode(query)}"


def _explain(status: int) -> str:
    if status == httpx.codes.UNAUTHORIZED:
        return "Polar no longer lets Janus in. Connect Polar again."
    if status == httpx.codes.FORBIDDEN:
        return "Polar needs your consent first. Open Polar Flow, accept what it asks, then try again."
    if status == httpx.codes.TOO_MANY_REQUESTS or status >= httpx.codes.INTERNAL_SERVER_ERROR:
        return "Polar is busy right now."
    return f"Polar refused the request ({status})."


def _request(method: str, url: str, *, accept: tuple[int, ...] = (), **options: Any) -> Any:
    """Send one request and return its JSON, or ``None`` for an empty answer."""
    try:
        response = httpx.request(
            method,
            url,
            timeout=_TIMEOUT,
            headers={"Accept": "application/json", **options.pop("headers", {})},
            **options,
        )
    except httpx.HTTPError as error:
        logger.warning("A Polar request failed: %s", type(error).__name__)
        raise PolarError("Polar could not be reached.") from error
    if response.status_code in accept:
        return None
    if not response.is_success:
        logger.warning("Polar answered %s", response.status_code)
        raise PolarError(_explain(response.status_code))
    if not response.content:
        return None
    try:
        return response.json()
    except ValueError as error:
        raise PolarError("Polar sent an answer Janus cannot read.") from error


def _api(method: str, path: str, token: str, **options: Any) -> Any:
    base = _fake_base_url()
    url = f"{base}/v3{path}" if base else f"{API_URL}{path}"
    return _request(method, url, headers={"Authorization": f"Bearer {token}"}, **options)


def sign_in(code: str, redirect_uri: str) -> PolarSignIn:
    """Exchange the callback's code and register the owner, which Polar requires before any data is given out.

    Raises:
        PolarError: When Polar refuses or cannot be reached.
    """
    base = _fake_base_url()
    answer = _request(
        "POST",
        f"{base}/v2/oauth2/token" if base else TOKEN_URL,
        auth=(config.settings.polar_client_id.strip(), config.settings.polar_client_secret.strip()),
        data={"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri},
    )
    if not isinstance(answer, dict) or not answer.get("access_token") or not answer.get("x_user_id"):
        raise PolarError("Polar sent an answer Janus cannot read.")
    found = PolarSignIn(str(answer["access_token"]), str(answer["x_user_id"]))
    # Polar wants an id of our own for the owner; a random one tells it nothing. 409: registered earlier.
    member = {"member-id": f"janus-{secrets.token_hex(8)}"}
    _api("POST", "/users", found.access_token, json=member, accept=(httpx.codes.CONFLICT,))
    return found


def unregister(signed_in: PolarSignIn) -> None:
    """End Janus' access at Polar.

    Raises:
        PolarError: When Polar refuses or cannot be reached.
    """
    _api("DELETE", f"/users/{signed_in.user_id}", signed_in.access_token)


def _field(entry: dict[str, Any], name: str) -> Any:
    """A value by its name; Polar spells some with dashes and some with underscores."""
    return entry.get(name, entry.get(name.replace("_", "-")))


def _seconds(duration: Any) -> int:
    match = _DURATION.fullmatch(str(duration))
    if match is None:
        return 0
    days, hours, minutes, seconds = (float(part or 0) for part in match.groups())
    return round(days * 86400 + hours * 3600 + minutes * 60 + seconds)


def _exercise(entry: dict[str, Any]) -> PolarExercise | None:
    started_at = datetime.fromisoformat(str(_field(entry, "start_time"))).replace(tzinfo=None)
    seconds = _seconds(entry.get("duration"))
    if not entry.get("id") or not seconds:
        return None
    metres = entry.get("distance")
    pulse = (_field(entry, "heart_rate") or {}).get("average")
    return PolarExercise(
        id=str(entry["id"]),
        sport=str(_field(entry, "detailed_sport_info") or entry.get("sport") or "OTHER").upper(),
        started_at=started_at,
        seconds=seconds,
        metres=float(metres) if metres else None,
        pulse=int(pulse) if pulse else None,
    )


def _night(entry: dict[str, Any]) -> PolarNight | None:
    stages = ("light_sleep", "deep_sleep", "rem_sleep", "unrecognized_sleep_stage")
    minutes = round(sum(int(_field(entry, stage) or 0) for stage in stages) / 60)
    if not minutes:
        return None
    score = _field(entry, "sleep_score")
    samples = [int(value) for value in (_field(entry, "heart_rate_samples") or {}).values() if value]
    return PolarNight(
        day=date.fromisoformat(str(entry["date"])),
        minutes=minutes,
        score=int(score) if score and score > 0 else None,
        pulse=round(sum(samples) / len(samples)) if samples else None,
    )


def _readable[T](entries: Any, read: Any) -> list[T]:
    """Every entry ``read`` understands; one odd entry must not hide the others."""
    found = []
    for entry in entries if isinstance(entries, list) else []:
        try:
            item = read(entry)
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            logger.warning("Skipped an entry from Polar: %s", type(error).__name__)
            continue
        if item is not None:
            found.append(item)
    return found


def exercises(token: str) -> list[PolarExercise]:
    """The training sessions uploaded in the last 30 days, though never those from before the owner connected.

    Raises:
        PolarError: When Polar refuses or cannot be reached.
    """
    return _readable(_api("GET", "/exercises", token), _exercise)


def nights(token: str) -> list[PolarNight]:
    """The nights of the last 28 days.

    Raises:
        PolarError: When Polar refuses or cannot be reached.
    """
    answer = _api("GET", "/users/sleep", token)
    return _readable(answer.get("nights") if isinstance(answer, dict) else None, _night)
