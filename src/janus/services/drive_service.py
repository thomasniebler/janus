"""The owner's Google Drive as Janus reads it: search files and read one as text.

Read-only by construction. Writes are a coach's own cells (``services/coach_sheet.py``) and the changes the owner
approves in chat (``services/drive_write_service.py``).
"""

from __future__ import annotations

import csv
import io
import re
from typing import Any

from sqlalchemy.orm import Session

from janus.connectors import google_drive
from janus.connectors.google_drive import GoogleDrive, GoogleDriveError
from janus.services import google_client, knowledge_parsing
from janus.services import oauth_connection_service as connections

#: Rows and columns of a coach's tab, of a tab read as text, and characters returned from one file.
SHEET_AREA = "A1:AZ400"
TEXT_AREA = "A1:AZ2000"
MAX_CHARS = 40_000

_EXPORTS = {google_drive.DOCUMENT_MIME: "text/markdown", google_drive.PRESENTATION_MIME: "text/plain"}
_FILE_ID = re.compile(r"[A-Za-z0-9_-]{20,200}")
NOT_ALLOWED = (
    "Janus may not use Google Drive yet. The user can allow it once: "
    "Settings → Connections → Calendar & tasks (/settings?tab=connections&sub=calendar), "
    "button “Allow Google Drive”. Then ask again."
)
_LINK_ID = re.compile(r"/d/([A-Za-z0-9_-]{20,200})")


def is_allowed(db: Session, user_id: int) -> bool:
    """Whether the owner's Google connection includes Drive."""
    connection = connections.get_connection(db, user_id, connections.GOOGLE)
    return bool(connection and google_client.DRIVE_SCOPE in (connection.scopes or []))


def needs_permission(db: Session, user_id: int) -> bool:
    """Whether Google is connected, but without Drive."""
    connection = connections.get_connection(db, user_id, connections.GOOGLE)
    return connection is not None and not is_allowed(db, user_id)


def open_drive(db: Session, user_id: int) -> GoogleDrive:
    """The owner's Drive.

    Raises:
        GoogleDriveError: When Google is not connected, Drive was not allowed, or the sign-in expired.
    """
    connection = connections.get_connection(db, user_id, connections.GOOGLE)
    if connection is None or google_client.DRIVE_SCOPE not in (connection.scopes or []):
        raise GoogleDriveError("Google Drive is not allowed yet. Allow it under Settings → Connections.")
    try:
        return GoogleDrive(connections.google_credentials(db, connection))
    except connections.ConnectionUnusableError as error:
        raise GoogleDriveError(str(error)) from error


def file_id_of(link_or_id: str) -> str:
    """The file id in a Google link, or the id itself.

    Raises:
        GoogleDriveError: When the text holds neither.
    """
    text = link_or_id.strip()
    match = _LINK_ID.search(text)
    if match:
        return match.group(1)
    if _FILE_ID.fullmatch(text):
        return text
    raise GoogleDriveError("This is not a link to a Google file.")


def search(
    db: Session, user_id: int, text: str, limit: int = 10, *, mime_type: str | None = None
) -> list[dict[str, Any]]:
    """The owner's files matching ``text``, last changed first; without a text, the latest ones."""
    files = open_drive(db, user_id).search(text, max(1, min(limit, 50)), mime_type)
    return [
        {
            "id": file["id"],
            "name": file.get("name", ""),
            "type": file.get("mimeType", ""),
            "modified_at": file.get("modifiedTime"),
            "link": file.get("webViewLink"),
        }
        for file in files
    ]


def _read_spreadsheet(drive: GoogleDrive, file_id: str, tab: str | None) -> tuple[str, list[str]]:
    _title, tabs = drive.spreadsheet(file_id)
    if tab is not None and tab not in tabs:
        raise GoogleDriveError(f"The spreadsheet has no tab named {tab!r}. Its tabs: {', '.join(tabs)}")
    chosen = tab or (tabs[0] if tabs else None)
    if chosen is None:
        return "", tabs
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerows(drive.values(file_id, f"{google_drive.quote_tab(chosen)}!{TEXT_AREA}"))
    return f"[tab: {chosen}]\n{buffer.getvalue()}", tabs


def read_file(db: Session, user_id: int, link_or_id: str, tab: str | None = None) -> dict[str, Any]:
    """One file as text, cut to :data:`MAX_CHARS`; of a spreadsheet, one tab (the first unless named).

    Raises:
        GoogleDriveError: When the file cannot be read, is too large, or has no text form.
    """
    file_id = file_id_of(link_or_id)
    drive = open_drive(db, user_id)
    file = drive.file(file_id)
    mime_type, name = file.get("mimeType", ""), file.get("name", "")
    tabs: list[str] | None = None
    if mime_type == google_drive.SPREADSHEET_MIME:
        text, tabs = _read_spreadsheet(drive, file_id, tab)
    elif mime_type in _EXPORTS:
        text = drive.export(file_id, _EXPORTS[mime_type]).decode("utf-8", errors="replace")
    else:
        check = knowledge_parsing.check_document(name, mime_type, int(file.get("size") or 0))
        if not check.accepted or check.extension is None:
            raise GoogleDriveError(f"“{name}” cannot be read: {check.reason}.")
        try:
            text = knowledge_parsing.parse_document(drive.download(file_id), check.extension)
        except knowledge_parsing.DocumentParseError as error:
            raise GoogleDriveError(f"“{name}” cannot be read: {error}.") from error
    result: dict[str, Any] = {"id": file_id, "name": name, "type": mime_type, "link": file.get("webViewLink")}
    if tabs is not None:
        result["tabs"] = tabs
    return {**result, "text": text[:MAX_CHARS], "truncated": len(text) > MAX_CHARS}
