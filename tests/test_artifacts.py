"""Artifacts: what Janus made, its versions, and that it outlives the chat it was made in."""

from types import SimpleNamespace

import pytest
from thread_fixtures import user as user

from janus import models
from janus.agent_toolboxes.artifacts import build_artifact_tools, keep_file
from janus.agent_toolboxes.shared import ToolContext
from janus.connectors.google_drive import GoogleDriveError
from janus.models_images import GeneratedImage
from janus.services import artifacts, drive_service, image_store
from janus.services.conversation_service import ConversationService
from janus.services.image_generation import SniffedImage
from janus.services.ui_blocks import UIBlockTurn


def _add(db, row):
    db.add(row)
    db.commit()
    return row


@pytest.fixture
def chat(db, user):
    """A thread under a topic."""
    topic = _add(db, models.TrackedTopic(user_id=user.id, slug="kitchen", title="Kitchen renovation"))
    main = _add(db, models.Conversation(user_id=user.id, is_main=True))
    return _add(db, models.Conversation(user_id=user.id, parent_id=main.id, title="Quotes", topic_id=topic.id))


@pytest.fixture
def context(db, user, chat):
    """What a chat turn in the thread hands to the tools."""
    return ToolContext(db=db, user=user, conversation_id=chat.id, ui_blocks=UIBlockTurn(available=True))


@pytest.fixture
def tools(context):
    """The artifact tools, by name."""
    return {tool.name: tool for tool in build_artifact_tools(context)}


@pytest.fixture
def images(tmp_path, monkeypatch):
    """An empty image folder."""
    monkeypatch.setattr(image_store.config.settings, "image_storage_dir", str(tmp_path))
    return tmp_path


def _image(db, user, chat_id):
    row = image_store.store_image(
        db,
        user_id=user.id,
        conversation_id=chat_id,
        prompt="A plan",
        provider="openai",
        model="m",
        data=b"png",
        sniffed=SniffedImage("image/png", "png", 1, 1),
    )
    return row.id


def _save_text(tools, text="Dear landlord", **fields):
    return tools["save_artifact"].invoke({"kind": "text", "title": "Letter", "content": text, **fields})


def test_a_text_is_kept_and_changed_as_a_new_version(client, db, chat, context, tools):
    """The card shows once per reply at its newest version; every version stays readable and says where it is from."""
    saved = _save_text(tools)
    assert (saved["version"], saved["topic"]["title"]) == (1, "Kitchen renovation")
    again = _save_text(tools, "Dear Ms Miller", artifact_id=saved["id"], note="with the name")
    assert (again["id"], again["version"]) == (saved["id"], 2)

    (block,) = context.ui_blocks.blocks()
    assert (block["type"], block["artifact_id"], block["artifact_version"]) == ("artifact", saved["id"], 2)

    page = client.get(f"/api/artifacts/{saved['id']}").json()
    assert [(v["number"], v["note"], v["source"]["title"]) for v in page["versions"]] == [
        (2, "with the name", "Quotes"),
        (1, None, "Quotes"),
    ]
    first = client.get(f"/api/artifacts/{saved['id']}/versions/1").json()
    assert first["text"] == "Dear landlord"
    assert tools["read_artifact"].invoke({"artifact_id": saved["id"]})["content"]["text"] == "Dear Ms Miller"
    assert client.get(f"/api/artifacts/{saved['id']}/versions/9").status_code == 404

    on_topic = client.get(f"/api/topics/{chat.topic_id}/contents").json()["artifacts"]
    assert [(row["title"], row["version"]) for row in on_topic] == [("Letter", 2)]


def test_tables_and_charts_are_checked_like_blocks(tools):
    """A wrong content says what is wrong, and another kind is no new version."""
    table = {"columns": ["Quote", "Price"], "rows": [["1", 9400]]}
    saved = tools["save_artifact"].invoke({"kind": "table", "title": "Quotes", "content": table})
    assert tools["read_artifact"].invoke({"artifact_id": saved["id"]})["content"]["block"]["rows"] == [["1", 9400]]
    for kind, content, problem in (
        ("table", {"columns": ["a"], "rows": [["1", "2"]]}, "2 cells"),
        ("chart", "a text", "is an object"),
        ("text", "  ", "must not be empty"),
        ("text", "x" * (artifacts.MAX_TEXT_CHARS + 1), "at most"),
    ):
        with pytest.raises(artifacts.ArtifactError, match=problem):
            tools["save_artifact"].invoke({"kind": kind, "title": "T", "content": content})
    with pytest.raises(artifacts.ArtifactError, match="is a table"):
        _save_text(tools, artifact_id=saved["id"])


def test_nobody_else_sees_or_changes_an_artifact(client, db, tools):
    """Another user's artifact reads as missing everywhere."""
    other = _add(db, models.User(username="other", hashed_password="x"))
    theirs = artifacts.save(db, other.id, kind="text", title="Secret", content={"text": "x"}).id
    assert client.get("/api/artifacts/").json() == []
    assert client.get(f"/api/artifacts/{theirs}").status_code == 404
    assert client.patch(f"/api/artifacts/{theirs}", json={"title": "Mine"}).status_code == 404
    assert client.delete(f"/api/artifacts/{theirs}").status_code == 404
    link = {"kind": "artifact", "item_id": theirs, "topic_id": None}
    assert client.put("/api/topics/links", json=link).status_code == 404
    with pytest.raises(artifacts.ArtifactError):
        _save_text(tools, artifact_id=theirs)


def test_it_can_be_found_renamed_filed_and_deleted(client, db, tools):
    """The user's own changes to an artifact."""
    saved = _save_text(tools)
    path = f"/api/artifacts/{saved['id']}"
    assert client.patch(path, json={"title": " Letter to  the landlord "}).json()["title"] == "Letter to the landlord"
    assert [row["id"] for row in client.get("/api/artifacts/", params={"text": "LANDLORD"}).json()] == [saved["id"]]
    assert client.get("/api/artifacts/", params={"text": "%"}).json() == []
    link = {"kind": "artifact", "item_id": saved["id"], "topic_id": None}
    assert client.put("/api/topics/links", json=link).json() is None
    assert client.get(path).json()["topic"] is None
    assert client.delete(path).status_code == 204
    assert db.query(models.ArtifactVersion).count() == 0


def test_the_id_of_a_deleted_artifact_is_not_given_away(db, user, tools):
    """The card of a deleted artifact stays in the chat; it must not lead to a later one."""
    first = _save_text(tools)["id"]
    artifacts.delete(db, user.id, first)
    assert _save_text(tools)["id"] > first


def test_an_image_that_is_an_artifact_outlives_its_chat(client, db, user, chat, images):
    """Deleting the chat takes its other images; deleting the artifact then removes the file."""
    kept, lost = _image(db, user, chat.id), _image(db, user, chat.id)
    artifact = artifacts.save(db, user.id, kind="image", title="Plan", image_id=kept, conversation_id=chat.id)
    assert ConversationService(db).delete_conversation_for_user(chat.id, user.id)
    assert client.get(f"/api/images/{kept}").status_code == 200
    assert client.get(f"/api/images/{lost}").status_code == 404
    page = client.get(f"/api/artifacts/{artifact.id}").json()
    assert (page["image_url"], page["versions"][0]["source"]) == (f"/api/images/{kept}", None)

    client.delete(f"/api/artifacts/{artifact.id}")
    assert db.query(GeneratedImage).count() == 0
    assert list(images.rglob("*.png")) == []


def test_deleting_an_artifact_leaves_the_image_in_the_chat(client, db, user, chat, images):
    """The chat still shows it; deleting the image itself removes its version."""
    image = _image(db, user, chat.id)
    first = artifacts.save(db, user.id, kind="image", title="Plan", image_id=image, conversation_id=chat.id)
    artifacts.delete(db, user.id, first.id)
    assert client.get(f"/api/images/{image}").status_code == 200

    second = artifacts.save(db, user.id, kind="image", title="Plan", image_id=image, conversation_id=chat.id).id
    assert client.delete(f"/api/images/{image}").status_code == 204
    assert client.get(f"/api/artifacts/{second}").status_code == 404


def test_only_the_newest_versions_are_kept(db, user, monkeypatch):
    """The oldest goes, the numbers go on."""
    monkeypatch.setattr(artifacts, "MAX_VERSIONS", 2)
    artifact = None
    for text in "abc":
        artifact = artifacts.save(db, user.id, kind="text", title="T", content={"text": text}, artifact=artifact)
    assert [version["number"] for version in artifacts.detail(db, user.id, artifact.id)["versions"]] == [3, 2]


def test_a_version_made_by_an_automation_names_it(db, user, chat):
    """An unattended run has no reply for a card, but the artifact says which automation made it."""
    definition = models.TriggerDefinition(
        user_id=user.id, name="Watch the mail", objective="Look", topic_id=chat.topic_id
    )
    _add(db, definition)
    run = models.RuntimeTrigger(
        user_id=user.id, trigger_id="t1", idempotency_key="k", task_id="t", kind="k", source="s"
    )
    run.definition_id = definition.id
    _add(db, run)
    tools = {tool.name: tool for tool in build_artifact_tools(ToolContext(db=db, user=user, trigger_id="t1"))}
    saved = _save_text(tools)
    assert (saved["topic"]["title"], saved["shown"]) == ("Kitchen renovation", "")
    versions = artifacts.detail(db, user.id, saved["id"])["versions"]
    assert versions[0]["source"] == {"kind": "automation", "id": definition.id, "title": "Watch the mail"}
    db.delete(definition)
    db.commit()
    assert artifacts.detail(db, user.id, saved["id"])["versions"][0]["source"] is None


def test_a_google_file_janus_made_gets_a_version_with_each_change(db, user, context, monkeypatch):
    """A file of the user's own stays out; what a change left is read from Google, and may be missing."""
    file = {"id": "file-1", "name": "Quotes", "link": "https://docs.google.com/spreadsheets/d/1"}
    assert "artifact_id" not in keep_file(context, "google_sheet", {**file, "id": "own"})
    assert keep_file(context, "google_sheet", {"error": "no"}) == {"error": "no"}

    rows = [["", "Quote 1"], ["Price", 9400]]
    made = keep_file(context, "google_sheet", file, made_of=rows)["artifact_id"]
    assert artifacts.content(db, user.id, made)["block"]["rows"] == [["Price", 9400]]

    answers = SimpleNamespace(text="[tab: Sheet1]\nWhat,Quote 1\nPrice,9400\nFitting,620\n")
    monkeypatch.setattr(drive_service, "read_file", lambda *args: {"text": answers.text})
    assert keep_file(context, "google_sheet", file, tab="Sheet1")["artifact_id"] == made
    assert artifacts.content(db, user.id, made)["block"]["rows"] == [["Price", "9400"], ["Fitting", "620"]]

    def offline(*args):
        raise GoogleDriveError("offline")

    monkeypatch.setattr(drive_service, "read_file", offline)
    keep_file(context, "google_sheet", file)
    db.expire_all()
    newest = artifacts.content(db, user.id, made)
    assert (newest["number"], newest["block"]) == (3, None)
    assert artifacts.detail(db, user.id, made)["external_url"] == file["link"]


def test_a_sheet_google_left_empty_is_kept_without_the_rows(db, user, context):
    """The file is there, but the rows never arrived: no version may show them."""
    file = {"id": "file-2", "name": "Quotes", "error": "The sheet was created but is still empty: offline"}
    answer = keep_file(context, "google_sheet", file, made_of=[["", "Quote 1"], ["Price", 9400]])
    assert answer["error"] == file["error"]
    assert artifacts.content(db, user.id, answer["artifact_id"])["block"] is None


def test_a_large_sheet_is_kept_as_its_beginning(db, user, context):
    """A block has a size limit; the rest is in Google."""
    rows = [[f"Column {n}" for n in range(12)]] + [["x" * 200] * 12 for _ in range(200)]
    made = keep_file(context, "google_sheet", {"id": "big", "name": "Big"}, made_of=rows)["artifact_id"]
    block = artifacts.content(db, user.id, made)["block"]
    assert len(block["columns"]) == 8 and 0 < len(block["rows"]) < 50


def test_a_deleted_user_leaves_nothing_behind(db, user, images):
    """An id may be used again."""
    image = _image(db, user, None)
    artifacts.save(db, user.id, kind="image", title="Plan", image_id=image)
    artifacts.delete_all_for_user(db, user.id)
    db.commit()
    assert (db.query(models.Artifact).count(), db.query(GeneratedImage).count()) == (0, 0)
    assert list(images.rglob("*.png")) == []
