"""Creating and changing Google Docs and Sheets: only the named file, never a formula, never more than was approved."""

import json

import pytest
from googleapiclient.discovery import build
from googleapiclient.http import HttpMockSequence

from janus import models
from janus.agent_toolboxes import drive as drive_toolbox
from janus.agent_toolboxes.shared import ToolContext
from janus.connectors import google_drive
from janus.connectors.google_drive import DOCUMENT_MIME, SPREADSHEET_MIME, GoogleDrive
from janus.services import drive_service

FILE_ID = "file-00000000000000000000000"
DOC = {"id": FILE_ID, "name": "Trip notes", "mimeType": DOCUMENT_MIME, "webViewLink": "https://docs.google.com/d"}
SHEET = {"id": FILE_ID, "name": "Budget", "mimeType": SPREADSHEET_MIME, "webViewLink": "https://docs.google.com/s"}
TABS = {"properties": {"title": "Budget"}, "sheets": [{"properties": {"title": "May"}}]}


@pytest.fixture
def call(db, monkeypatch):
    """Run one of the writing tools against Google's next answers; returns its answer and the requests."""
    user = models.User(username="writer", hashed_password="x")
    db.add(user)
    db.commit()
    monkeypatch.setattr(drive_service, "open_drive", lambda db, user_id: GoogleDrive(None))
    tools = {tool.name: tool for tool in drive_toolbox.build_drive_write_tools(ToolContext(db=db, user=user))}

    def run(name, arguments, *answers):
        bodies = [body if isinstance(body, bytes) else json.dumps(body) for body in answers]
        sequence = HttpMockSequence([({"status": "200"}, body) for body in bodies])
        monkeypatch.setattr(google_drive, "build_service", lambda api, version, _: build(api, version, http=sequence))
        return tools[name].invoke(arguments), sequence.request_sequence

    return run


def _change_doc(**more):
    return {"file": FILE_ID, "file_name": "Trip notes", **more}


def _change_sheet(**more):
    return {"file": FILE_ID, "file_name": "budget", "tab": "May", **more}


def test_a_document_is_created_from_markdown(call):
    """Google converts the Markdown; the user gets the link."""
    answer, requests = call("create_google_doc", {"name": " Trip  notes ", "text": "# Plan"}, DOC)

    assert answer == {"id": FILE_ID, "name": "Trip notes", "link": "https://docs.google.com/d", "artifact_id": 1}
    uri, method, body, _headers = requests[0]
    sent = body.decode() if isinstance(body, bytes) else body
    assert method == "POST" and "/upload/drive/v3/files" in uri
    assert "text/markdown" in sent and "# Plan" in sent and DOCUMENT_MIME in sent


def test_text_is_added_at_the_end_of_a_document(call):
    """Added text starts on its own line."""
    answer, requests = call("change_google_doc", _change_doc(text="Buy tickets"), DOC, b"Old text", {})
    assert answer["changed"] == "added at the end"
    insert = json.loads(requests[-1][2])["requests"][0]["insertText"]
    assert insert == {"endOfSegmentLocation": {}, "text": "\nBuy tickets"}


def test_one_passage_is_replaced(call):
    """The passage is found first, then replaced by Google."""
    done = {"replies": [{"replaceAllText": {"occurrencesChanged": 1}}]}
    arguments = _change_doc(text="Friday", replace="Monday")
    answer, requests = call("change_google_doc", arguments, DOC, b"We leave on Monday.", done)
    assert answer["changed"] == "replaced"
    change = json.loads(requests[-1][2])["requests"][0]["replaceAllText"]
    assert change == {"containsText": {"text": "Monday", "matchCase": True}, "replaceText": "Friday"}

    answer, _requests = call("change_google_doc", arguments, DOC, b"We leave on Monday.", {"replies": [{}]})
    assert "did not find" in answer["error"]


@pytest.mark.parametrize(
    ("change", "file", "text", "message"),
    [
        ({"text": "x", "replace": "Monday"}, DOC, b"Monday or Monday", "2 times"),
        ({"text": "x", "replace": "Sunday"}, DOC, b"Monday", "not in the document"),
        ({"text": "x", "replace": "a\nb"}, DOC, b"", "single paragraph"),
        ({"text": " "}, DOC, b"", "no text"),
        ({"text": "x"}, {**DOC, "name": "Tax return"}, b"", "named “Tax return”"),
        ({"text": "x"}, SHEET, b"", "not a Google Doc"),
    ],
)
def test_a_document_is_left_alone_when_the_change_does_not_fit(call, change, file, text, message):
    """Nothing is sent to change the document."""
    answer, requests = call("change_google_doc", _change_doc(**change), file, text)
    assert message in answer["error"]
    assert all(method == "GET" for _uri, method, _body, _headers in requests)


def test_a_sheet_is_created_with_its_rows(call):
    """Cells are sent as they are, so text never becomes a formula."""
    created = {"spreadsheetId": FILE_ID, "spreadsheetUrl": "https://docs.google.com/s"}
    rows = [["From", "Mon"], ["2027-03-01", 40]]
    answer, requests = call("create_google_sheet", {"name": "Plan", "rows": rows}, created, {})
    assert (answer["link"], answer["tab"], "error" in answer) == ("https://docs.google.com/s", "Sheet1", False)
    assert "valueInputOption=RAW" in requests[1][0]
    assert json.loads(requests[1][2])["values"] == rows


@pytest.mark.parametrize(
    ("rows", "grid"), [([list(range(30))], (1000, 30)), ([[1]] * 1500, (1500, 26)), ([[1]], (1000, 26))]
)
def test_a_new_sheet_is_large_enough_for_its_rows(call, rows, grid):
    """Google refuses cells outside a tab, and a new tab has 1,000 rows and 26 columns unless told otherwise."""
    _answer, requests = call("create_google_sheet", {"name": "Plan", "rows": rows}, {"spreadsheetId": FILE_ID}, {})
    sent = json.loads(requests[0][2])["sheets"][0]["properties"]["gridProperties"]
    assert (sent["rowCount"], sent["columnCount"]) == grid


def test_a_sheet_that_stayed_empty_is_reported_with_its_link(call, monkeypatch):
    """The file exists by then, so the user must hear of it."""

    def fail(self, file_id, area, rows):
        raise google_drive.GoogleDriveError("Google is busy right now.")

    monkeypatch.setattr(GoogleDrive, "write_area", fail)
    answer, _requests = call("create_google_sheet", {"name": "Plan", "rows": [[1]]}, {"spreadsheetId": FILE_ID})
    assert answer["id"] == FILE_ID and "still empty" in answer["error"]


def test_cells_are_written_and_the_old_ones_returned(call):
    """A gap leaves its cell alone, even when that cell holds a formula."""
    arguments = _change_sheet(rows=[[5, None], ["=1+1", 7]], start_cell="z9")
    answer, requests = call("change_google_sheet", arguments, SHEET, TABS, {"values": [[1, "=A1"]]}, {})
    assert (answer["area"], answer["before"]) == ("'May'!Z9:AA10", [[1, "=A1"]])
    uri, method, body, _headers = requests[-1]
    assert method == "PUT" and "valueInputOption=RAW" in uri
    assert json.loads(body)["values"] == [[5, None], ["=1+1", 7]]


def test_rows_are_added_below_the_table(call):
    """Without a cell the rows go to the end."""
    added = {"updates": {"updatedRange": "May!A5:B5"}}
    answer, requests = call("change_google_sheet", _change_sheet(rows=[["Rent", 800]]), SHEET, TABS, added)
    assert answer["area"] == "May!A5:B5"
    assert ":append" in requests[-1][0] and "valueInputOption=RAW" in requests[-1][0]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"rows": [[1, 2]], "start_cell": "Y9"}, "Cell Z9 holds a formula"),
        ({"rows": [[1]], "start_cell": "9A"}, "not a cell"),
        ({"rows": [[1]], "tab": "June"}, "no tab named 'June'"),
        ({"rows": [[]]}, "no cells"),
        ({"rows": [[1] * 2001]}, "At most 2000 cells"),
        ({"rows": [[1]], "file_name": "Other"}, "Nothing was changed"),
    ],
)
def test_a_sheet_is_left_alone_when_the_change_does_not_fit(call, change, message):
    """Nothing is sent to change the sheet."""
    answer, requests = call("change_google_sheet", _change_sheet(**change), SHEET, TABS, {"values": [[1, "=A1"]]})
    assert message in answer["error"]
    assert all(method == "GET" for _uri, method, _body, _headers in requests)
