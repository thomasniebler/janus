"""Which failed runs are tried again, when, and what a run that was given up on says.

A failure is *permanent* when another attempt would fail the same way: a refusal by policy, a malformed request, a
provider that rejects the credentials or the request itself. Everything else is *transient* and is tried again: a
timeout, a lost connection, a rate limit, a provider's server error, a locked database, and any error this module
does not know. An unknown error is retried because giving up on a run that a second attempt would have finished is
the worse mistake.

See ``docs/docs/tech-spec/background-workers-runtime.md#retry-policy``.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator

from janus.triggers import SkippedRunError, TerminalTriggerError

#: HTTP answers that say the request itself is wrong; sending it again changes nothing.
PERMANENT_HTTP_STATUS = frozenset({400, 401, 403, 404, 405, 410, 413, 422})
#: The longest wait before another attempt.
MAX_DELAY_SECONDS = 900.0
_CHAIN_DEPTH = 6

REASON_SKIPPED = "Skipped, not failed: nothing was attempted."
REASON_PERMANENT = "Not tried again: another attempt would fail the same way."
REASON_BY_HAND = "Tried again by hand."


def _chain(error: BaseException) -> Iterator[BaseException]:
    """The error and what caused it, a few links deep."""
    seen: set[int] = set()
    link: BaseException | None = error
    while link is not None and id(link) not in seen and len(seen) < _CHAIN_DEPTH:
        seen.add(id(link))
        yield link
        link = link.__cause__ or link.__context__


def _http_status(error: BaseException) -> int | None:
    """The HTTP status an SDK or HTTP client error carries, if any."""
    for holder in (error, getattr(error, "response", None)):
        status = getattr(holder, "status_code", None)
        if isinstance(status, int) and not isinstance(status, bool):
            return status
    return None


def is_permanent(error: BaseException) -> bool:
    """Whether another attempt would fail the same way."""
    for link in _chain(error):
        if isinstance(link, (TerminalTriggerError, PermissionError, NotImplementedError)):
            return True
        if _http_status(link) in PERMANENT_HTTP_STATUS:
            return True
    return False


def retry_delay(base_seconds: float, attempt: int, *, rng: Callable[[], float] | None = None) -> float:
    """Seconds to wait after failed attempt number ``attempt``: doubled each time, capped, with jitter.

    The jitter spreads the wait over the upper half of the doubled delay, so runs that failed together (a provider
    outage) do not all come back in the same second. A base of ``0`` retries on the next poll.
    """
    if base_seconds <= 0:
        return 0.0
    full = min(base_seconds * (2 ** max(attempt - 1, 0)), MAX_DELAY_SECONDS)
    return full * (0.5 + 0.5 * (rng or random.random)())


def ended_reason(error: BaseException, attempt_count: int) -> str:
    """Why a run that ends ``exhausted`` is not tried again, in words a user can read."""
    if any(isinstance(link, SkippedRunError) for link in _chain(error)):
        return REASON_SKIPPED
    if is_permanent(error):
        return REASON_PERMANENT
    return f"Gave up after {attempt_count} attempt{'' if attempt_count == 1 else 's'}."


__all__ = [
    "MAX_DELAY_SECONDS",
    "PERMANENT_HTTP_STATUS",
    "REASON_BY_HAND",
    "REASON_PERMANENT",
    "REASON_SKIPPED",
    "ended_reason",
    "is_permanent",
    "retry_delay",
]
