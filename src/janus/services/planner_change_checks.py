"""Whether a calendar source changed since Janus last read it, asked cheaply and often.

A full sync reads every event of the window, which is too much for every minute. A change check is one small
request per calendar ("anything changed since then?"), so the planner worker can ask every minute and sync only the
source that says yes. ``since`` is when the last successful sync began to read, kept in this process: after a
restart the first full sync sets it again. A source that cannot answer (no check for its provider, or the request
failed, for which a connector answers ``None``) is left to the full sync on its interval.
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta
from typing import Any

#: Clocks differ by seconds: ask a little further back. At worst one sync finds nothing new.
CLOCK_SLACK = timedelta(seconds=5)

_lock = threading.Lock()
_read_since: dict[int, datetime] = {}


def note_synced(account_id: int, started: datetime) -> None:
    """Remember when the sync that just succeeded began to read the source."""
    with _lock:
        _read_since[account_id] = started


def forget(account_id: int | None = None) -> None:
    """Drop what is remembered for one source, or for all."""
    with _lock:
        if account_id is None:
            _read_since.clear()
        else:
            _read_since.pop(account_id, None)


def changed(account_id: int, connector: Any) -> bool:
    """Whether the source reports a change since its last sync; ``False`` when it cannot be told."""
    with _lock:
        since = _read_since.get(account_id)
    check = getattr(connector, "changed_since", None)
    if since is None or check is None:
        return False
    return bool(check(since - CLOCK_SLACK))
