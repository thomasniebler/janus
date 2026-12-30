"""Artifacts: what Janus made and the user keeps, with its versions.

A text, a table or a chart is saved by Janus (``agent_toolboxes/artifacts.py``); a generated image and a Google file
Janus created become artifacts by themselves. An artifact belongs to the user, not to the chat: deleting the chat
leaves it (:func:`keep_images`), and only :func:`delete` removes it. Of a Google file only the versions Janus made
are known here; what it looks like now is in Google.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Literal, get_args

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, undefer
from sqlalchemy.sql import Select

from janus import models
from janus.models_images import GeneratedImage
from janus.services import image_store, topic_links, ui_blocks
from janus.time_utils import utcnow

ArtifactKind = Literal["text", "table", "chart", "image", "google_doc", "google_sheet"]
#: The kinds Janus stores itself, and so can write a new version of.
OwnKind = Literal["text", "table", "chart"]

MAX_TITLE_CHARS = 200
MAX_TEXT_CHARS = 60_000
#: The oldest version goes when an artifact has more.
MAX_VERSIONS = 50
MAX_LISTED = 100


class ArtifactError(ValueError):
    """The artifact is not there or not the user's, or its content is not usable; the message says which."""


def _line(text: str | None, limit: int = MAX_TITLE_CHARS) -> str:
    cleaned = " ".join((text or "").split())
    return cleaned if len(cleaned) <= limit else f"{cleaned[: limit - 1]}…"


def checked_content(kind: str, content: Any) -> dict[str, Any]:
    """What a version of an own kind stores: a Markdown text, or a table or chart block.

    Raises:
        ArtifactError: When the content does not fit the kind.
    """
    if kind not in get_args(OwnKind):
        raise ArtifactError(f"kind must be one of: {', '.join(get_args(OwnKind))}")
    if kind == "text":
        if not isinstance(content, str) or not content.strip():
            raise ArtifactError("the content of a text is Markdown, and it must not be empty")
        if len(content) > MAX_TEXT_CHARS:
            raise ArtifactError(f"a text has at most {MAX_TEXT_CHARS} characters")
        return {"text": content}
    if not isinstance(content, dict):
        raise ArtifactError(f"the content of a {kind} is an object, as in render_ui")
    try:
        return {"block": ui_blocks.validate_block({**content, "type": kind})}
    except ui_blocks.UIBlockError as error:
        raise ArtifactError(str(error)) from error


def get(db: Session, user_id: int, artifact_id: int) -> models.Artifact:
    """One of the user's artifacts.

    Raises:
        ArtifactError: When there is none with this id.
    """
    artifact = models.Artifact
    row = db.query(artifact).filter(artifact.id == artifact_id, artifact.user_id == user_id).first()
    if row is None:
        raise ArtifactError(f"there is no artifact with the id {artifact_id}")
    return row


def of_file(db: Session, user_id: int, external_id: str) -> models.Artifact | None:
    """The artifact of a Google file, if Janus made the file."""
    artifact = models.Artifact
    return db.query(artifact).filter(artifact.user_id == user_id, artifact.external_id == external_id).first()


def _definition_id(db: Session, trigger_id: str | None) -> int | None:
    run = models.RuntimeTrigger
    return db.query(run.definition_id).filter(run.trigger_id == trigger_id).scalar() if trigger_id else None


def _drop(db: Session, version: models.ArtifactVersion) -> list[str]:
    """Delete a version, and its image unless a chat still shows that; returns the files to remove (no commit)."""
    image = db.get(GeneratedImage, version.image_id) if version.image_id else None
    db.delete(version)
    if image is None or image.conversation_id is not None:
        return []
    db.delete(image)
    return [str(image.path)]


def save(
    db: Session,
    user_id: int,
    *,
    kind: ArtifactKind,
    title: str | None,
    content: dict[str, Any] | None = None,
    note: str | None = None,
    artifact: models.Artifact | None = None,
    image_id: str | None = None,
    external: tuple[str, str | None] | None = None,
    conversation_id: int | None = None,
    trigger_id: str | None = None,
) -> models.Artifact:
    """Add a version to ``artifact``, or make a new artifact of version 1, and commit.

    A new artifact takes the topic of the automation or the chat it is made in. ``external`` is the id and the address
    of a Google file.

    Raises:
        ArtifactError: When the new version is of another kind, or a new artifact has no title.
    """
    definition_id = _definition_id(db, trigger_id)
    if artifact is None:
        if not _line(title):
            raise ArtifactError("an artifact needs a title")
        topic = topic_links.topic_of_run(db, user_id, definition_id=definition_id, conversation_id=conversation_id)
        external_id, external_url = external or (None, None)
        artifact = models.Artifact(
            user_id=user_id,
            kind=kind,
            title=_line(title),
            topic_id=topic["id"] if topic else None,
            external_id=external_id,
            external_url=external_url if ui_blocks.is_allowed_href(external_url or "") else None,
        )
        db.add(artifact)
    elif artifact.kind != kind:
        raise ArtifactError(f"artifact {artifact.id} is a {artifact.kind}, so its new version must be one too")
    else:
        artifact.title = _line(title) or artifact.title
        artifact.updated_at = utcnow()
    versions = list(artifact.versions)
    artifact.versions.append(
        models.ArtifactVersion(
            number=versions[-1].number + 1 if versions else 1,
            note=_line(note) or None,
            content=content,
            image_id=image_id,
            conversation_id=conversation_id,
            definition_id=definition_id,
        )
    )
    files = [path for version in versions[: -MAX_VERSIONS + 1] for path in _drop(db, version)]
    db.commit()
    image_store.delete_files(files)
    return artifact


def delete(db: Session, user_id: int, artifact_id: int) -> None:
    """Delete an artifact with its versions; a Google file itself stays, and so does an image a chat still shows.

    Raises:
        ArtifactError: When there is none with this id.
    """
    artifact = get(db, user_id, artifact_id)
    files = [path for version in list(artifact.versions) for path in _drop(db, version)]
    db.delete(artifact)
    db.commit()
    image_store.delete_files(files)


def delete_all_for_user(db: Session, user_id: int) -> None:
    """Before a user is deleted: remove their artifacts and the images no chat shows (no commit)."""
    files: list[str] = []
    for artifact in db.query(models.Artifact).filter(models.Artifact.user_id == user_id).all():
        files += [path for version in list(artifact.versions) for path in _drop(db, version)]
        db.delete(artifact)
    db.flush()
    image_store.delete_files(files)


def rename(db: Session, user_id: int, artifact_id: int, title: str) -> models.Artifact:
    """Give an artifact another title; a Google file keeps its own name.

    Raises:
        ArtifactError: When there is none with this id, or the title is empty.
    """
    artifact = get(db, user_id, artifact_id)
    if not _line(title):
        raise ArtifactError("an artifact needs a title")
    artifact.title = _line(title)
    db.commit()
    return artifact


def _version_images() -> Select[Any]:
    return select(models.ArtifactVersion.image_id).where(models.ArtifactVersion.image_id.is_not(None))


def keep_images(db: Session, conversation_id: int) -> None:
    """Before a chat is deleted: take the images that are artifacts out of it (no commit)."""
    db.query(GeneratedImage).filter(
        GeneratedImage.conversation_id == conversation_id, GeneratedImage.id.in_(_version_images())
    ).update({GeneratedImage.conversation_id: None, GeneratedImage.message_id: None}, synchronize_session=False)
    db.expire_all()


def forget_image(db: Session, user_id: int, image_id: str) -> None:
    """Before an image is deleted: remove its version, and the artifact with its last one (no commit)."""
    version = (
        db.query(models.ArtifactVersion)
        .join(models.Artifact)
        .filter(models.ArtifactVersion.image_id == image_id, models.Artifact.user_id == user_id)
        .first()
    )
    if version is not None:
        db.delete(version if len(version.artifact.versions) > 1 else version.artifact)


def _source(version: models.ArtifactVersion) -> dict[str, Any] | None:
    """Where a version was made: its automation, else its chat, while they exist."""
    if version.definition is not None:
        return {"kind": "automation", "id": version.definition.id, "title": version.definition.name}
    chat = version.conversation
    if chat is None:
        return None
    return {"kind": "chat", "id": chat.id, "title": "Main chat" if chat.is_main else chat.title or "Untitled chat"}


def summary(artifact: models.Artifact, version: models.ArtifactVersion | None = None) -> dict[str, Any]:
    """An artifact as a card or a list shows it, with its newest version."""
    newest = version or artifact.versions[-1]
    return {
        "id": artifact.id,
        "kind": artifact.kind,
        "title": artifact.title,
        "version": newest.number,
        "note": newest.note,
        "image_url": image_store.image_url(newest.image_id) if newest.image_id else None,
        "external_url": artifact.external_url,
        "topic": {"id": artifact.topic.id, "title": artifact.topic.title} if artifact.topic else None,
        "updated_at": artifact.updated_at,
    }


def _newest(artifact_ids: Iterable[int], db: Session) -> dict[int, models.ArtifactVersion]:
    version = models.ArtifactVersion
    numbers = (
        select(version.artifact_id, func.max(version.number).label("number"))
        .where(version.artifact_id.in_(list(artifact_ids)))
        .group_by(version.artifact_id)
        .subquery()
    )
    rows = db.query(version).join(
        numbers, (version.artifact_id == numbers.c.artifact_id) & (version.number == numbers.c.number)
    )
    return {row.artifact_id: row for row in rows}


def list_all(
    db: Session, user_id: int, *, topic_id: int | None = None, text: str = "", limit: int = MAX_LISTED
) -> list[dict[str, Any]]:
    """The user's artifacts, last changed first; only those of a topic, or with ``text`` in their title, if given."""
    artifact = models.Artifact
    query = db.query(artifact).options(joinedload(artifact.topic)).filter(artifact.user_id == user_id)
    if topic_id is not None:
        query = query.filter(artifact.topic_id == topic_id)
    if text.strip():
        query = query.filter(artifact.title.icontains(text.strip(), autoescape=True))
    rows = query.order_by(artifact.updated_at.desc(), artifact.id.desc()).limit(limit).all()
    newest = _newest([row.id for row in rows], db)
    return [summary(row, newest[row.id]) for row in rows if row.id in newest]


def detail(db: Session, user_id: int, artifact_id: int) -> dict[str, Any]:
    """One artifact and its versions, newest first, without their contents.

    Raises:
        ArtifactError: When there is none with this id.
    """
    artifact = get(db, user_id, artifact_id)
    versions = [
        {
            "number": version.number,
            "note": version.note,
            "created_at": version.created_at,
            "source": _source(version),
        }
        for version in reversed(artifact.versions)
    ]
    return {**summary(artifact), "versions": versions}


def content(db: Session, user_id: int, artifact_id: int, number: int | None = None) -> dict[str, Any]:
    """What one version holds (the newest one without a ``number``): ``text``, ``block`` or ``image_url``.

    Raises:
        ArtifactError: When the artifact or the version is not there.
    """
    artifact = get(db, user_id, artifact_id)
    version = models.ArtifactVersion
    query = db.query(version).options(undefer(version.content)).filter(version.artifact_id == artifact.id)
    if number is not None:
        query = query.filter(version.number == number)
    row = query.order_by(version.number.desc()).first()
    if row is None:
        raise ArtifactError(f"artifact {artifact_id} has no version {number}")
    stored = row.content or {}
    return {
        "number": row.number,
        "text": stored.get("text"),
        "block": stored.get("block"),
        "image_url": image_store.image_url(row.image_id) if row.image_id else None,
    }


def card(artifact: models.Artifact) -> dict[str, Any]:
    """The chat block of an artifact, as it is now."""
    newest = summary(artifact)
    return ui_blocks.validate_block(
        {
            "type": "artifact",
            "artifact_id": artifact.id,
            "kind": artifact.kind,
            "title": _line(artifact.title, ui_blocks.MAX_TITLE_CHARS),
            "artifact_version": newest["version"],
        }
    )


def fill(db: Session, user_id: int, block: dict[str, Any]) -> dict[str, Any]:
    """A validated ``artifact`` block with what is known about the artifact; other blocks unchanged."""
    if block.get("type") != "artifact":
        return block
    try:
        return {**card(get(db, user_id, block["artifact_id"])), "id": block["id"]}
    except ArtifactError as error:
        raise ui_blocks.UIBlockError(str(error)) from error


__all__ = [
    "ArtifactError",
    "ArtifactKind",
    "MAX_TEXT_CHARS",
    "MAX_VERSIONS",
    "OwnKind",
    "card",
    "checked_content",
    "content",
    "delete",
    "delete_all_for_user",
    "detail",
    "fill",
    "forget_image",
    "get",
    "keep_images",
    "list_all",
    "of_file",
    "rename",
    "save",
    "summary",
]
