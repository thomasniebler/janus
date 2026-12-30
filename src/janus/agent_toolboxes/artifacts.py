"""Artifacts for the agent: keep what it made for the user, find it again, and change it as a new version.

``save_artifact`` keeps a text, a table or a chart. Images and Google files are kept by the tools that make them,
through :func:`keep_file` and ``services.artifacts.save``.
"""

from __future__ import annotations

import csv
import io
import logging
from typing import Any

from langchain_core.tools import BaseTool, tool

from janus import models
from janus.agent_toolboxes.shared import ToolContext, clamp_limit, run_isolated_tool_mutation
from janus.connectors.google_drive import GoogleDriveError
from janus.services import artifacts, drive_service
from janus.services.ui_blocks import MAX_TABLE_COLUMNS, MAX_TABLE_ROWS, UIBlockError, UIBlockTurn
from janus.tool_registry import ToolRegistryEntry

logger = logging.getLogger("janus")

ARTIFACTS_TOOL_ID = "artifacts"
_MAX_COLUMN_CHARS = 60
_MAX_CELL_CHARS = 300


def _show(context: ToolContext, artifact: models.Artifact) -> bool:
    """Put the artifact's card below the chat reply, once; ``False`` where no card can be shown."""
    turn = context.ui_blocks
    if not isinstance(turn, UIBlockTurn) or not turn.available:
        return False
    try:
        turn.put_artifact(artifacts.card(artifact))
    except UIBlockError:
        return False
    return True


def _saved(context: ToolContext, artifact: models.Artifact) -> dict[str, Any]:
    is_shown = _show(context, artifact)
    newest = artifacts.summary(artifact)
    return {
        **{key: newest[key] for key in ("id", "title", "kind", "version", "topic")},
        "link": f"/memory?tab=artifacts&artifact={artifact.id}",
        "shown": "The user sees it as a card below your reply. Do not repeat its content." if is_shown else "",
    }


def build_artifact_tools(context: ToolContext) -> list[BaseTool]:
    """Build the tools that save, list and read the user's artifacts."""
    db, user_id = context.db, context.user.id

    @tool("save_artifact")
    def save_artifact(
        kind: artifacts.OwnKind,
        title: str,
        content: str | dict[str, Any],
        note: str | None = None,
        artifact_id: int | None = None,
    ) -> dict[str, Any]:
        """Keep something you made for the user as an artifact: they find it again without this chat.

        Use it for what the user will want again: a letter, a plan, a summary over several paragraphs, a comparison.
        Not for a normal answer. ``content`` of a ``text`` is Markdown; of a ``table`` it is {columns, rows} and of a
        ``chart`` {kind, labels, series, unit?}, as in render_ui. To change one, pass its ``artifact_id`` with the whole
        new content: that makes a new version, and the older ones stay. ``note`` says in a few words what changed.
        It takes the topic of this chat; link_to_topic with kind ``artifact`` gives it another.
        """

        def save(session: Any) -> dict[str, Any]:
            known = artifacts.get(session, user_id, artifact_id) if artifact_id is not None else None
            saved = artifacts.save(
                session,
                user_id,
                kind=kind,
                title=title,
                content=artifacts.checked_content(kind, content),
                note=note,
                artifact=known,
                conversation_id=context.conversation_id,
                trigger_id=context.trigger_id,
            )
            return _saved(context, saved)

        return run_isolated_tool_mutation(context, lambda session: session, save)

    @tool("list_artifacts")
    def list_artifacts(text: str = "", topic_id: int | None = None, limit: int = 20) -> list[dict[str, Any]]:
        """List what you made for the user before, last changed first; ``text`` is searched in the titles."""
        return artifacts.list_all(db, user_id, topic_id=topic_id, text=text, limit=clamp_limit(limit, 50))

    @tool("read_artifact")
    def read_artifact(artifact_id: int, version: int | None = None) -> dict[str, Any]:
        """Read an artifact with its content (the newest version unless named) and the list of its versions.

        A Google file may have been changed since by the user: read it with read_drive_file before you change it.
        """
        return {
            **artifacts.detail(db, user_id, artifact_id),
            "content": artifacts.content(db, user_id, artifact_id, version),
        }

    return [save_artifact, list_artifacts, read_artifact]


def _table(rows: list[list[Any]], title: str) -> dict[str, Any] | None:
    """The start of a sheet as a table block: the first row is its header."""
    width = min(max((len(row) for row in rows), default=0), MAX_TABLE_COLUMNS)
    if not width:
        return None

    def cell(value: Any) -> Any:
        return value[:_MAX_CELL_CHARS] if isinstance(value, str) else value

    filled = [[cell(value) for value in row[:width]] + [None] * (width - len(row)) for row in rows]
    columns = [str(name if name not in (None, "") else " ")[:_MAX_COLUMN_CHARS] for name in filled[0]]
    block = {"title": title[:120], "columns": columns, "rows": filled[1 : MAX_TABLE_ROWS + 1]}
    while block["rows"]:
        try:
            return artifacts.checked_content("table", block)
        except artifacts.ArtifactError:  # over the size of a block
            block["rows"] = block["rows"][: len(block["rows"]) // 2]
    return None


def _as_it_is_now(context: ToolContext, kind: str, file: dict[str, Any], tab: str | None) -> dict[str, Any] | None:
    """What a Google file holds after Janus changed it; ``None`` when Google does not answer."""
    try:
        text = str(drive_service.read_file(context.db, context.user.id, file["id"], tab)["text"])
    except GoogleDriveError:
        logger.info("A changed Google file could not be read again for its version")
        return None
    if kind == "google_doc":
        return {"text": text}
    _tab_line, _, table = text.partition("\n")
    return _table([list(row) for row in csv.reader(io.StringIO(table))], str(file.get("name") or ""))


def keep_file(
    context: ToolContext,
    kind: artifacts.ArtifactKind,
    file: dict[str, Any],
    *,
    made_of: str | list[list[Any]] | None = None,
    tab: str | None = None,
) -> dict[str, Any]:
    """Keep a Google file Janus created (``made_of`` is its content), or a new version of one it changed.

    A file Janus did not create stays out: it is the user's document. Returns ``file``, which is what the tool answers.
    """
    if "id" not in file:
        return file
    user_id, name = context.user.id, str(file.get("name") or "")
    if made_of is None and artifacts.of_file(context.db, user_id, file["id"]) is None:
        return file
    content: dict[str, Any] | None
    if "error" in file:  # the file is there, its content did not arrive
        content = None
    elif isinstance(made_of, str):
        content = {"text": made_of}
    elif made_of is not None:
        content = _table(made_of, name)
    else:
        content = _as_it_is_now(context, kind, file, tab)

    def save(session: Any) -> int:
        saved = artifacts.save(
            session,
            user_id,
            kind=kind,
            title=name,
            content=content,
            artifact=artifacts.of_file(session, user_id, file["id"]),
            external=(file["id"], file.get("link")),
            conversation_id=context.conversation_id,
            trigger_id=context.trigger_id,
        )
        _show(context, saved)
        return int(saved.id)

    return {**file, "artifact_id": run_isolated_tool_mutation(context, lambda session: session, save)}


ARTIFACTS_ENTRY = ToolRegistryEntry(
    id=ARTIFACTS_TOOL_ID,
    # A saved text can quote mail or web pages.
    reads_untrusted_content=True,
    display_name="Artifacts",
    description="Keep texts, tables and charts Janus made for the user, with their versions, and find them again.",
    required_capabilities=("core",),
    # Writes only what Janus itself made, inside Janus, and never deletes.
    operation="mixed",
    risk_level="low",
    confirmation="never",
    docs_ref="tools.md#artifacts",
    builder=lambda context: build_artifact_tools(context.tool_context),
)

__all__ = ["ARTIFACTS_ENTRY", "ARTIFACTS_TOOL_ID", "build_artifact_tools", "keep_file"]
