"""Short, readable messages for errors of Google's APIs, whose own text is a raw request dump."""

from __future__ import annotations

import json
import re

from googleapiclient.errors import HttpError

#: The APIs Janus calls, by the service name Google Cloud knows them under.
_API_NAMES = {
    "calendar-json.googleapis.com": "Google Calendar API",
    "tasks.googleapis.com": "Google Tasks API",
    "drive.googleapis.com": "Google Drive API",
    "sheets.googleapis.com": "Google Sheets API",
    "docs.googleapis.com": "Google Docs API",
}
#: The page to enable an API, as Google names it in its error; service and project are all that is taken from it.
_ENABLE_PAGE = re.compile(r"/apis/api/([a-z0-9-]+\.googleapis\.com)/overview\?project=([a-z0-9:.-]{1,64})")
_CONSOLE = "https://console.cloud.google.com/apis"


def reasons(error: HttpError) -> str:
    """The machine-readable reasons of a Google error, joined; its free text is not used."""
    try:
        body = json.loads(error.content.decode("utf-8")).get("error", {})
        found = [entry.get("reason", "") for key in ("errors", "details") for entry in body.get(key, [])]
        return " ".join([*found, str(body.get("status", ""))])
    except (ValueError, AttributeError, TypeError):
        return ""


def disabled_api(error: HttpError) -> str | None:
    """What to do when the Google Cloud project has the API switched off; ``None`` for any other error.

    The message ends with the address of the page that enables the API, which the frontend shows as a link.
    """
    found = reasons(error)
    if "accessNotConfigured" not in found and "SERVICE_DISABLED" not in found:
        return None
    page = _ENABLE_PAGE.search(error.content.decode("utf-8", "replace"))
    service, project = page.groups() if page else (None, None)
    name = _API_NAMES.get(service or "")
    subject = f"The {name}" if name else "A Google API that Janus needs"
    url = f"{_CONSOLE}/api/{service}/overview?project={project}" if name else f"{_CONSOLE}/library"
    return f"{subject} is not enabled. Enable it, wait a few minutes, then try again: {url}"


def explain(error: Exception) -> str:
    """The message to show for a failed planner source; errors that are not Google's keep their own text."""
    if not isinstance(error, HttpError):
        return str(error)
    disabled = disabled_api(error)
    if disabled:
        return disabled
    status = int(error.resp.status)
    found = reasons(error)
    if status == 401 or "insufficientPermissions" in found or "ACCESS_TOKEN_SCOPE_INSUFFICIENT" in found:
        return "Google access is missing. Connect Google again under Settings → Connections."
    if status == 429 or status >= 500 or "ateLimitExceeded" in found:
        return "Google is busy right now. Janus tries again with the next sync."
    return f"Google refused the request ({status})."
