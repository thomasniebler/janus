"""Create a Google Doc or Sheet, and change one, for a tool call the owner approved.

Nothing here deletes, moves or shares a file. A change names the file next to its id, so the approval card shows the
owner which file is meant; a name that does not match is refused. Google keeps the earlier versions of every file.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.orm import Session

from janus.coaches import plan as coach_plan
from janus.connectors import google_drive
from janus.connectors.google_drive import GoogleDrive, GoogleDriveError, quote_tab
from janus.services import drive_service

#: An approval card shows at most 24,000 characters of one argument, and a longer call is refused there.
MAX_TEXT_CHARS = 20_000
MAX_CELLS = 2_000
MAX_NAME_CHARS = 200
FIRST_TAB = "Sheet1"

Cell = str | float | int | bool | None
Rows = list[list[Cell]]

_START_CELL = re.compile(r"([A-Z]{1,3})([1-9]\d{0,5})")


def _name(value: str) -> str:
    cleaned = " ".join(value.split())
    if not cleaned or len(cleaned) > MAX_NAME_CHARS:
        raise GoogleDriveError(f"A file needs a name of at most {MAX_NAME_CHARS} characters.")
    return cleaned


def _text(value: str) -> str:
    if not value.strip():
        raise GoogleDriveError("There is no text to write.")
    if len(value) > MAX_TEXT_CHARS:
        raise GoogleDriveError(f"At most {MAX_TEXT_CHARS} characters at once.")
    return value


def _checked_rows(rows: Rows) -> Rows:
    if not rows or not any(rows):
        raise GoogleDriveError("There are no cells to write.")
    if sum(len(row) for row in rows) > MAX_CELLS:
        raise GoogleDriveError(f"At most {MAX_CELLS} cells at once.")
    return rows


def _open(db: Session, user_id: int, link_or_id: str, name: str, mime_type: str) -> tuple[GoogleDrive, dict[str, Any]]:
    """The file to change, once its type and its name are what the caller says."""
    file_id = drive_service.file_id_of(link_or_id)
    drive = drive_service.open_drive(db, user_id)
    file = {**drive.file(file_id), "id": file_id}
    if file.get("mimeType") != mime_type:
        kind = "Google Doc" if mime_type == google_drive.DOCUMENT_MIME else "Google Sheet"
        raise GoogleDriveError(f"“{file.get('name', '')}” is not a {kind}, so it cannot be changed here.")
    if " ".join(name.split()).casefold() != " ".join(str(file.get("name", "")).split()).casefold():
        raise GoogleDriveError(f"This file is named “{file.get('name', '')}”, not “{name}”. Nothing was changed.")
    return drive, file


def create_document(db: Session, user_id: int, name: str, markdown: str) -> dict[str, Any]:
    """Create a Google Doc from Markdown."""
    title, text = _name(name), _text(markdown)
    file = drive_service.open_drive(db, user_id).create_document(title, text)
    return {"id": file["id"], "name": file.get("name", title), "link": file.get("webViewLink")}


def create_spreadsheet(db: Session, user_id: int, name: str, rows: Rows) -> dict[str, Any]:
    """Create a Google Sheet whose first tab holds ``rows``."""
    title, cells = _name(name), _checked_rows(rows)
    drive = drive_service.open_drive(db, user_id)
    file = drive.create_spreadsheet(title, FIRST_TAB, len(cells), max(len(row) for row in cells))
    result = {"id": file["spreadsheetId"], "name": title, "link": file.get("spreadsheetUrl"), "tab": FIRST_TAB}
    try:
        drive.write_area(file["spreadsheetId"], f"{quote_tab(FIRST_TAB)}!A1", cells)
    except GoogleDriveError as error:
        return {**result, "error": f"The sheet was created but is still empty: {error}"}
    return result


def change_document(
    db: Session, user_id: int, link_or_id: str, name: str, text: str, replace: str | None = None
) -> dict[str, Any]:
    """Replace one passage of a Google Doc, or add ``text`` at its end when ``replace`` is ``None``.

    Raises:
        GoogleDriveError: When the passage is missing or not unique, or Google refuses.
    """
    drive, file = _open(db, user_id, link_or_id, name, google_drive.DOCUMENT_MIME)
    result = {"id": file["id"], "name": file.get("name"), "link": file.get("webViewLink")}
    if replace is None:
        current = drive.plain_text(file["id"])
        added = _text(text)
        drive.append_text(file["id"], added if not current.strip() or added.startswith("\n") else f"\n{added}")
        return {**result, "changed": "added at the end"}
    if len(text) > MAX_TEXT_CHARS:
        raise GoogleDriveError(f"At most {MAX_TEXT_CHARS} characters at once.")
    if not replace.strip() or "\n" in replace:
        raise GoogleDriveError("The passage to replace must be text from a single paragraph.")
    found = drive.plain_text(file["id"]).count(replace)
    if found != 1:
        problem = "is not in the document" if not found else f"is in the document {found} times; quote more of it"
        raise GoogleDriveError(f"The passage {problem}. Nothing was changed.")
    if not drive.replace_text(file["id"], replace, text):
        raise GoogleDriveError("Google did not find the passage. Nothing was changed.")
    return {**result, "changed": "replaced"}


def _area(tab: str, start_cell: str, rows: Rows) -> tuple[str, str, int]:
    match = _START_CELL.fullmatch(start_cell.strip().upper())
    if match is None:
        raise GoogleDriveError(f"{start_cell!r} is not a cell; use a form such as B4.")
    first, row = coach_plan.letters_index(match.group(1)), int(match.group(2))
    last = coach_plan.column_letter(first + max(len(line) for line in rows) - 1)
    return f"{quote_tab(tab)}!{match.group(1)}{row}:{last}{row + len(rows) - 1}", match.group(1), row


def change_spreadsheet(
    db: Session, user_id: int, link_or_id: str, name: str, tab: str, rows: Rows, start_cell: str | None = None
) -> dict[str, Any]:
    """Write a block of cells from ``start_cell`` on, or add rows below the table when it is ``None``.

    The answer holds the values from ``before``. A block that covers a formula is refused.
    """
    cells = _checked_rows(rows)
    drive, file = _open(db, user_id, link_or_id, name, google_drive.SPREADSHEET_MIME)
    _title, tabs = drive.spreadsheet(file["id"])
    if tab not in tabs:
        raise GoogleDriveError(f"The spreadsheet has no tab named {tab!r}. Its tabs: {', '.join(tabs)}")
    result = {"id": file["id"], "name": file.get("name"), "link": file.get("webViewLink")}
    if start_cell is None:
        return {**result, "area": drive.append_rows(file["id"], tab, cells)}
    area, letters, row = _area(tab, start_cell, cells)
    before = drive.values(file["id"], area, formulas=True)
    for down, line in enumerate(before):
        for right, value in enumerate(line):
            is_written = right < len(cells[down]) and cells[down][right] is not None
            if is_written and isinstance(value, str) and value.startswith("="):
                cell = f"{coach_plan.column_letter(coach_plan.letters_index(letters) + right)}{row + down}"
                raise GoogleDriveError(f"Cell {cell} holds a formula. Nothing was changed.")
    drive.write_area(file["id"], area, cells)
    return {**result, "area": area, "before": before}
