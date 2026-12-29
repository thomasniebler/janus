"""Google Drive: what is asked of Google, and how files become text."""

import json

import pytest
from googleapiclient.discovery import build
from googleapiclient.http import HttpMockSequence

from janus import models
from janus.agent_toolboxes import drive as drive_toolbox
from janus.agent_toolboxes.common import build_common_tools
from janus.agent_toolboxes.shared import ToolContext
from janus.capability_profile import user_connected_capabilities
from janus.connectors import google_drive
from janus.connectors.google_drive import GoogleDrive, GoogleDriveError
from janus.services import drive_service, google_client
from janus.services import oauth_connection_service as connections

FILE_ID = "file-00000000000000000000000"


@pytest.fixture
def google(monkeypatch):
    """Answer the next Google requests with the given bodies; returns the recorded requests."""

    def answer(*responses):
        sequence = HttpMockSequence(
            [
                ({"status": str(status)}, body if isinstance(body, bytes) else json.dumps(body))
                for status, body in responses
            ]
        )
        monkeypatch.setattr(
            google_drive, "build_service", lambda api, version, creds: build(api, version, http=sequence)
        )
        return sequence.request_sequence

    return answer


@pytest.fixture
def owner(db) -> models.User:
    """A user whose Google connection includes Drive."""
    user = models.User(username="files", hashed_password="x")
    db.add(user)
    db.commit()
    blob = json.dumps({"token": "t", "refresh_token": "r", "client_id": "c", "client_secret": "s"})
    scopes = [google_client.DRIVE_SCOPE]
    connections.upsert_connection(db, user.id, connections.GOOGLE, account_email=None, credentials=blob, scopes=scopes)
    db.commit()
    return user


@pytest.fixture
def signed_in(monkeypatch):
    """Skip the token refresh."""
    monkeypatch.setattr(connections, "google_credentials", lambda db, connection: None)


def test_the_client_can_not_delete_move_or_share():
    """Janus may hold access to the whole Drive, so the client must not offer more than it needs."""
    public = {name for name in vars(GoogleDrive) if not name.startswith("_")}
    reading = {"search", "file", "export", "download", "plain_text", "spreadsheet", "values", "tab_tops", "cells"}
    creating = {"create_document", "create_spreadsheet"}
    changing = {"append_text", "replace_text", "write_cells", "write_area", "append_rows"}
    assert public == reading | creating | changing


def test_search_escapes_the_text_and_sorts_by_change(google):
    """Search escapes the text and sorts by change."""
    files = [{"id": "a", "modifiedTime": "2027-01-01"}, {"id": "b", "modifiedTime": "2027-02-01"}]
    requests = google((200, {"files": files}))

    found = GoogleDrive(None).search("it's' or trashed = true", 5, google_drive.SPREADSHEET_MIME)

    assert [file["id"] for file in found] == ["b", "a"]
    uri = requests[0][0].replace("+", " ")
    assert "it%5C%27s%5C%27" in uri
    assert "orderBy" not in uri


def test_write_cells_sends_raw_values(google):
    """Write cells sends raw values."""
    requests = google((200, {}))
    GoogleDrive(None).write_cells(FILE_ID, "It's mine", {"F5": 30, "P4": "=HYPERLINK()", "G4": None})

    uri, method, body, _headers = requests[0]
    sent = json.loads(body)
    assert method == "POST" and uri.split("?")[0].endswith("values:batchUpdate")
    assert sent["valueInputOption"] == "RAW", "text must never become a formula"
    assert sent["data"][0] == {"range": "'It''s mine'!F5", "values": [[30]]}
    assert sent["data"][2]["values"] == [[""]]
    GoogleDrive(None).write_cells(FILE_ID, "Tab", {})
    assert len(requests) == 1


def test_cells_come_back_in_order_with_empty_ones(google):
    """Cells come back in order with empty ones."""
    google((200, {"valueRanges": [{"values": [[40]]}, {}, {"values": [["=A1"]]}]}))
    assert GoogleDrive(None).cells(FILE_ID, "Year", ["A1", "B1", "C1"]) == [40, None, "=A1"]
    assert GoogleDrive(None).cells(FILE_ID, "Year", []) == []


@pytest.mark.parametrize(
    ("status", "body", "message"),
    [
        (403, {"error": {"errors": [{"reason": "accessNotConfigured"}]}}, "API .*is not enabled"),
        (403, {"error": {"details": [{"reason": "SERVICE_DISABLED"}]}}, "API .*is not enabled"),
        (403, {"error": {"errors": [{"reason": "insufficientPermissions"}]}}, "Allow it again"),
        (403, {"error": {"status": "PERMISSION_DENIED"}}, "does not allow this"),
        (404, {"error": {}}, "was not found"),
        (400, b"not json", r"refused the request \(400\)"),
    ],
)
def test_refusals_are_explained(google, status, body, message):
    """Refusals are explained."""
    google((status, body))
    with pytest.raises(GoogleDriveError, match=message):
        GoogleDrive(None).file(FILE_ID)


def test_an_unreachable_google_is_explained(monkeypatch):
    """An unreachable Google is explained."""

    class Request:
        def execute(self):
            raise ConnectionResetError

    with pytest.raises(GoogleDriveError, match="could not be reached"):
        GoogleDrive(None)._run(Request())


def test_a_spreadsheet_is_read_tab_by_tab(db, owner, signed_in, google):
    """A spreadsheet is read tab by tab."""
    sheet = {"properties": {"title": "Plan"}, "sheets": [{"properties": {"title": name}} for name in ("One", "Two")]}
    file = {"name": "Plan", "mimeType": google_drive.SPREADSHEET_MIME, "webViewLink": "https://docs.google.com/x"}
    google((200, file), (200, sheet), (200, {"values": [["a, b", 1], ["c"]]}))

    result = drive_service.read_file(
        db, owner.id, f"https://docs.google.com/spreadsheets/d/{FILE_ID}/edit#gid=0", "Two"
    )

    assert result["text"] == '[tab: Two]\n"a, b",1\nc\n'
    assert (result["tabs"], result["truncated"], result["id"]) == (["One", "Two"], False, FILE_ID)
    google((200, file), (200, sheet))
    with pytest.raises(GoogleDriveError, match="Its tabs: One, Two"):
        drive_service.read_file(db, owner.id, FILE_ID, "Three")


def test_documents_are_exported_and_files_parsed(db, owner, signed_in, google, monkeypatch):
    """Documents are exported and files parsed."""
    google((200, {"name": "Notes", "mimeType": google_drive.DOCUMENT_MIME}), (200, b"# Title"))
    assert drive_service.read_file(db, owner.id, FILE_ID)["text"] == "# Title"

    monkeypatch.setattr(drive_service, "MAX_CHARS", 4)
    google((200, {"name": "a.txt", "mimeType": "text/plain", "size": "5"}), (200, b"hello"))
    result = drive_service.read_file(db, owner.id, FILE_ID)
    assert (result["text"], result["truncated"]) == ("hell", True)


@pytest.mark.parametrize(
    "file",
    [
        {"name": "film.mp4", "mimeType": "video/mp4", "size": "10"},
        {"name": "huge.pdf", "mimeType": "application/pdf", "size": str(50 * 1024 * 1024)},
    ],
)
def test_unreadable_files_are_refused_before_the_download(db, owner, signed_in, google, file):
    """Unreadable files are refused before the download."""
    requests = google((200, file))
    with pytest.raises(GoogleDriveError, match="cannot be read"):
        drive_service.read_file(db, owner.id, FILE_ID)
    assert len(requests) == 1


@pytest.mark.parametrize("text", ["", "hello", "https://example.com/d/short", "../../etc/passwd"])
def test_only_google_links_and_ids_are_accepted(text):
    """Only Google links and ids are accepted."""
    with pytest.raises(GoogleDriveError, match="not a link"):
        drive_service.file_id_of(text)


def test_drive_needs_its_own_permission(db, owner):
    """Drive needs its own permission."""
    other = models.User(username="other", hashed_password="x")
    db.add(other)
    db.commit()

    assert "drive" in user_connected_capabilities(db, owner)
    assert "drive" not in user_connected_capabilities(db, other)
    with pytest.raises(GoogleDriveError, match="not allowed yet"):
        drive_service.open_drive(db, other.id)
    with pytest.raises(GoogleDriveError, match="Reconnect"):
        connection = connections.get_connection(db, owner.id, connections.GOOGLE)
        connection.credentials = "broken"
        drive_service.open_drive(db, owner.id)


def test_the_tools_search_read_and_explain(db, owner, signed_in, google):
    """The tools search read and explain."""
    search, read, check = drive_toolbox.build_drive_tools(ToolContext(db=db, user=owner))
    requests = google((200, {"files": [{"id": "a", "name": "Plan", "mimeType": "text/plain"}]}))
    assert search.invoke({"text": "plan", "kind": "document"})["files"][0]["name"] == "Plan"
    assert "google-apps.document" in requests[0][0]
    google((404, {}), (404, {}), (404, {}))
    assert "not found" in check.invoke({"file": FILE_ID})["error"]
    assert "not found" in search.invoke({"text": "plan"})["error"]
    assert "not found" in read.invoke({"file": FILE_ID})["error"]


def test_unattended_runs_do_not_get_drive_by_default(db, owner):
    """Unattended runs do not get drive by default."""
    from janus import tool_policy
    from janus.agent_tools import DEFAULT_TOOL_REGISTRY

    entries = [entry for entry in DEFAULT_TOOL_REGISTRY.entries() if entry.id in ("drive", "drive.write", "coaches")]
    _offered, confirmed = tool_policy.unattended_tool_sets(db, owner.id, entries, task_mode="trigger")
    assert confirmed == {"coaches"}


def test_only_a_google_account_without_drive_is_told_how_to_allow_it(db, owner):
    """Otherwise Janus would just say in chat that it cannot open the file."""

    def core_tools(user):
        return {tool.name: tool for tool in build_common_tools(ToolContext(db=db, user=user))}

    assert "google_drive_permission" not in core_tools(owner)
    other = models.User(username="other", hashed_password="x")
    db.add(other)
    db.commit()
    assert "google_drive_permission" not in core_tools(other)
    connections.upsert_connection(db, other.id, connections.GOOGLE, account_email=None, credentials="{}", scopes=[])
    db.commit()
    assert "Allow Google Drive" in core_tools(other)["google_drive_permission"].invoke({})
