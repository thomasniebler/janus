"""Google Drive, Docs and Sheets: find files, read them, create a document or spreadsheet, and change one.

Janus may be allowed to use the whole Drive, so this client is the limit: it has no way to delete, move or share a
file. :meth:`GoogleDrive.write_cells` is only called for the spreadsheet a coach was set up with
(``services/coach_sheet.py``); every other change comes from a tool call the owner approved
(``services/drive_write_service.py``). Errors carry a message that is safe to show the owner.
"""

from __future__ import annotations

import io
import logging
from typing import Any

import httplib2
from google.auth.exceptions import GoogleAuthError
from google.oauth2.credentials import Credentials
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload

from janus.connectors import google_errors
from janus.connectors.google import build_service

logger = logging.getLogger(__name__)

DOCUMENT_MIME = "application/vnd.google-apps.document"
SPREADSHEET_MIME = "application/vnd.google-apps.spreadsheet"
PRESENTATION_MIME = "application/vnd.google-apps.presentation"
_FILE_FIELDS = "id, name, mimeType, modifiedTime, size, webViewLink"


class GoogleDriveError(RuntimeError):
    """Google refused or could not be reached; the message is safe to show the owner."""


def _explain(error: Exception) -> str:
    if not isinstance(error, HttpError):
        return "Google could not be reached."
    disabled = google_errors.disabled_api(error)
    if disabled:
        return disabled
    status = int(error.resp.status)
    reasons = google_errors.reasons(error)
    if status == 401 or "insufficientPermissions" in reasons or "ACCESS_TOKEN_SCOPE_INSUFFICIENT" in reasons:
        return "Google Drive access is missing. Allow it again under Settings → Connections."
    if status == 403:
        return "Google does not allow this for the file."
    if status == 404:
        return "The file was not found in your Google Drive."
    if status == 429 or status >= 500:
        return "Google is busy right now."
    return f"Google refused the request ({status})."


def quote_tab(tab: str) -> str:
    """A tab's name as A1 notation needs it."""
    return "'" + tab.replace("'", "''") + "'"


class GoogleDrive:
    """One owner's Drive, through the credentials of their Google connection."""

    def __init__(self, credentials: Credentials) -> None:
        """Keep the credentials; the API clients are built per call, as they are not thread-safe."""
        self._credentials = credentials

    def _run(self, request: Any) -> Any:
        try:
            return request.execute()
        except (HttpError, GoogleAuthError, httplib2.HttpLib2Error, OSError) as error:
            logger.warning(
                "A Google Drive request failed: %s %s", type(error).__name__, getattr(error, "status_code", "")
            )
            raise GoogleDriveError(_explain(error)) from error

    def _drive(self) -> Any:
        return build_service("drive", "v3", self._credentials).files()

    def _sheets(self) -> Any:
        return build_service("sheets", "v4", self._credentials).spreadsheets()

    def search(self, text: str, limit: int, mime_type: str | None = None) -> list[dict[str, Any]]:
        """Files whose name or content matches ``text`` (all files when it is empty), last changed first."""
        clauses = ["trashed = false"]
        if text.strip():
            escaped = text.strip().replace("\\", "\\\\").replace("'", "\\'")
            clauses.append(f"(name contains '{escaped}' or fullText contains '{escaped}')")
        if mime_type:
            clauses.append(f"mimeType = '{mime_type}'")
        # Google refuses to sort a full-text search, so the matches are sorted here.
        ordering = {} if text.strip() else {"orderBy": "modifiedTime desc"}
        page = self._run(
            self._drive().list(
                q=" and ".join(clauses),
                pageSize=limit,
                fields=f"files({_FILE_FIELDS})",
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
                **ordering,
            )
        )
        return sorted(page.get("files", []), key=lambda file: file.get("modifiedTime", ""), reverse=True)

    def file(self, file_id: str) -> dict[str, Any]:
        """One file's name, type and size."""
        return self._run(self._drive().get(fileId=file_id, fields=_FILE_FIELDS, supportsAllDrives=True))

    def export(self, file_id: str, mime_type: str) -> bytes:
        """A Google document converted to ``mime_type``."""
        return self._run(self._drive().export(fileId=file_id, mimeType=mime_type))

    def download(self, file_id: str) -> bytes:
        """The content of an ordinary file; the caller checks its size first."""
        buffer = io.BytesIO()
        try:
            download = MediaIoBaseDownload(buffer, self._drive().get_media(fileId=file_id, supportsAllDrives=True))
            done = False
            while not done:
                _progress, done = download.next_chunk()
        except (HttpError, GoogleAuthError, httplib2.HttpLib2Error, OSError) as error:
            raise GoogleDriveError(_explain(error)) from error
        return buffer.getvalue()

    def create_document(self, name: str, markdown: str) -> dict[str, Any]:
        """A new Google Doc in the owner's My Drive, converted from Markdown."""
        media = MediaIoBaseUpload(io.BytesIO(markdown.encode("utf-8")), mimetype="text/markdown")
        body = {"name": name, "mimeType": DOCUMENT_MIME}
        return self._run(self._drive().create(body=body, media_body=media, fields=_FILE_FIELDS))

    def plain_text(self, file_id: str) -> str:
        """The text of a Google Doc without any markup."""
        return self.export(file_id, "text/plain").decode("utf-8-sig", errors="replace").replace("\r\n", "\n")

    def _change_document(self, file_id: str, change: dict[str, Any]) -> dict[str, Any]:
        documents = build_service("docs", "v1", self._credentials).documents()
        answer = self._run(documents.batchUpdate(documentId=file_id, body={"requests": [change]}))
        return (answer.get("replies") or [{}])[0]

    def append_text(self, file_id: str, text: str) -> None:
        """Add plain text at the end of a Google Doc."""
        self._change_document(file_id, {"insertText": {"endOfSegmentLocation": {}, "text": text}})

    def replace_text(self, file_id: str, old: str, new: str) -> int:
        """Replace every occurrence of ``old`` in a Google Doc; returns how many there were."""
        change = {"replaceAllText": {"containsText": {"text": old, "matchCase": True}, "replaceText": new}}
        return int(self._change_document(file_id, change).get("replaceAllText", {}).get("occurrencesChanged", 0))

    def create_spreadsheet(self, name: str, tab: str, rows: int, columns: int) -> dict[str, Any]:
        """A new, empty Google Sheet in the owner's My Drive, with one tab of at least the given size."""
        grid = {"rowCount": max(rows, 1000), "columnCount": max(columns, 26)}
        body = {"properties": {"title": name}, "sheets": [{"properties": {"title": tab, "gridProperties": grid}}]}
        return self._run(self._sheets().create(body=body, fields="spreadsheetId,spreadsheetUrl"))

    def spreadsheet(self, file_id: str) -> tuple[str, list[str]]:
        """A spreadsheet's title and the names of its tabs."""
        data = self._run(self._sheets().get(spreadsheetId=file_id, fields="properties.title,sheets.properties.title"))
        return data["properties"]["title"], [entry["properties"]["title"] for entry in data.get("sheets", [])]

    def values(self, file_id: str, area: str, *, formulas: bool = False) -> list[list[Any]]:
        """The cells of ``area`` (A1 notation) as numbers and text, or as the formulas behind them."""
        data = self._run(
            self._sheets()
            .values()
            .get(
                spreadsheetId=file_id,
                range=area,
                valueRenderOption="FORMULA" if formulas else "UNFORMATTED_VALUE",
                dateTimeRenderOption="SERIAL_NUMBER",
            )
        )
        return data.get("values", [])

    def tab_tops(self, file_id: str, tabs: list[str], area: str) -> list[list[list[Any]]]:
        """The cells of ``area`` in each of ``tabs``, with one request."""
        if not tabs:
            return []
        data = self._run(
            self._sheets()
            .values()
            .batchGet(
                spreadsheetId=file_id,
                ranges=[f"{quote_tab(tab)}!{area}" for tab in tabs],
                valueRenderOption="UNFORMATTED_VALUE",
                dateTimeRenderOption="SERIAL_NUMBER",
            )
        )
        return [entry.get("values", []) for entry in data.get("valueRanges", [])]

    def write_area(self, file_id: str, area: str, rows: list[list[Any]]) -> None:
        """Write a block of cells exactly as given: text never becomes a formula, ``None`` leaves a cell alone."""
        values = self._sheets().values()
        self._run(values.update(spreadsheetId=file_id, range=area, valueInputOption="RAW", body={"values": rows}))

    def append_rows(self, file_id: str, tab: str, rows: list[list[Any]]) -> str:
        """Add rows below the table of a tab, as given; returns the area they went into."""
        request = (
            self._sheets()
            .values()
            .append(
                spreadsheetId=file_id,
                range=f"{quote_tab(tab)}!A1",
                valueInputOption="RAW",
                insertDataOption="INSERT_ROWS",
                body={"values": rows},
            )
        )
        return str(self._run(request).get("updates", {}).get("updatedRange", ""))

    def cells(self, file_id: str, tab: str, cells: list[str]) -> list[Any]:
        """The current content of single cells, formulas as text; empty cells are ``None``."""
        if not cells:
            return []
        data = self._run(
            self._sheets()
            .values()
            .batchGet(
                spreadsheetId=file_id,
                ranges=[f"{quote_tab(tab)}!{cell}" for cell in cells],
                valueRenderOption="FORMULA",
                dateTimeRenderOption="SERIAL_NUMBER",
            )
        )
        found = [entry.get("values", [[None]])[0][0] for entry in data.get("valueRanges", [])]
        return [None if value == "" else value for value in found]

    def write_cells(self, file_id: str, tab: str, values: dict[str, float | str | None]) -> None:
        """Write single cells exactly as given: text never becomes a formula, ``None`` empties the cell."""
        if not values:
            return
        body = {
            "valueInputOption": "RAW",
            "data": [
                {"range": f"{quote_tab(tab)}!{cell}", "values": [["" if value is None else value]]}
                for cell, value in values.items()
            ],
        }
        self._run(self._sheets().values().batchUpdate(spreadsheetId=file_id, body=body))
