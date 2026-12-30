"""Images and documents the user attaches to chat messages.

The client uploads a file first (:func:`store`) and names it by id in the message frame; :func:`owned` finds the
rows again, always scoped to the owner. The files lie under ``image_storage_dir`` and count towards the same per-user
allowance as generated images (``services/image_store.py``).

The model sees an image as a picture and reads a document as text, extracted once at the upload
(``services/knowledge_parsing.py``) and always marked as untrusted: a file can hold somebody else's words. What was
attached stays in the chat; it does not become a knowledge source.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable, Sequence
from datetime import timedelta

from sqlalchemy.orm import Session

from janus import models, prompt_injection
from janus.services import image_store, knowledge_parsing, page_context
from janus.services.image_generation import ImageGenerationError, sniff_image
from janus.services.llm_messages import MessageAttachment
from janus.time_utils import utcnow

logger = logging.getLogger(__name__)

IMAGE, DOCUMENT = "image", "document"

#: Largest image; the providers refuse much larger ones, and the web client sends a smaller copy of a photo.
MAX_IMAGE_BYTES = 3_500_000
MAX_UPLOAD_BYTES = knowledge_parsing.MAX_DOCUMENT_BYTES
#: Characters kept of a document.
MAX_TEXT_CHARS = 400_000
MAX_NAME_CHARS = 120
#: An upload that was never sent is removed after this.
UNSENT_LIFETIME = timedelta(days=1)

#: Pseudo tool id recorded in the turn trace for an attached document.
TOOL_ID = "attached_document"
_CUT_NOTE = "\n\n[… the rest of the document was cut]"


class AttachmentError(ValueError):
    """The file cannot be attached; the message says why, for the user."""


def _name(filename: str | None, fallback: str) -> str:
    return page_context.clean_text((filename or "").replace("\\", "/").rsplit("/", 1)[-1], MAX_NAME_CHARS) or fallback


def _read(filename: str | None, mime_type: str | None, data: bytes) -> tuple[str, str, str, str | None]:
    """The file's kind, MIME type, extension and text, decided from its content where that is possible."""
    try:
        image = sniff_image(data)
    except ImageGenerationError:
        image = None
    if image is not None:
        if len(data) > MAX_IMAGE_BYTES:
            raise AttachmentError(f"The image is larger than {MAX_IMAGE_BYTES / 1_000_000:.1f} MB.")
        return IMAGE, image.mime_type, image.extension, None
    check = knowledge_parsing.check_document(filename, mime_type, len(data))
    if not check.accepted or check.extension is None or check.mime_type is None:
        raise AttachmentError(f"This file cannot be attached: {check.reason}.")
    try:
        text = knowledge_parsing.parse_document(data, check.extension)
    except knowledge_parsing.DocumentParseError as error:
        raise AttachmentError("No text could be read from this document.") from error
    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS] + _CUT_NOTE
    return DOCUMENT, check.mime_type, check.extension.lstrip("."), text


def store(
    db: Session, user_id: int, *, filename: str | None, mime_type: str | None, data: bytes
) -> models.ChatAttachment:
    """Keep an uploaded file until its message is sent. Commits.

    Raises :class:`AttachmentError` for a file the chat cannot use and ``image_store.ImageStorageFull`` when the
    user's allowance is used up.
    """
    kind, checked_type, extension, text = _read(filename, mime_type, data)
    _remove_unsent(db, user_id)
    attachment_id = image_store.new_image_id()
    row = models.ChatAttachment(
        id=attachment_id,
        user_id=user_id,
        kind=kind,
        name=_name(filename, kind),
        mime_type=checked_type,
        size_bytes=len(data),
        path=f"{user_id}/uploads/{attachment_id}.{extension}",
        text=text,
    )
    with image_store.user_lock(user_id):
        image_store.ensure_capacity(db, user_id, len(data))
        _write(row.path, data)
        try:
            db.add(row)
            db.commit()
        except Exception:
            db.rollback()
            image_store.delete_files([row.path])
            raise
    return row


def _write(relative: str, data: bytes) -> None:
    target = image_store.resolve_path(relative)
    if target is None:  # pragma: no cover - neither the id nor the user id can hold a path separator
        raise ValueError("attachment path escapes the storage directory")
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(data)


def _remove(db: Session, rows: Sequence[models.ChatAttachment]) -> None:
    paths = [str(row.path) for row in rows]
    for row in rows:
        db.delete(row)
    db.commit()
    image_store.delete_files(paths)


def _remove_unsent(db: Session, user_id: int) -> None:
    attachment = models.ChatAttachment
    rows = db.query(attachment).filter(
        attachment.user_id == user_id,
        attachment.created_at < utcnow().replace(tzinfo=None) - UNSENT_LIFETIME,
        ~attachment.messages.any(),
    )
    if stale := rows.all():
        _remove(db, stale)


def owned(db: Session, user_id: int, ids: Iterable[str]) -> list[models.ChatAttachment]:
    """The user's attachments with these ids, in that order; unknown and foreign ids are left out."""
    wanted = list(dict.fromkeys(ids))
    if not wanted:
        return []
    attachment = models.ChatAttachment
    found = {
        row.id: row for row in db.query(attachment).filter(attachment.id.in_(wanted), attachment.user_id == user_id)
    }
    return [found[item] for item in wanted if item in found]


def delete_unsent(db: Session, user_id: int, attachment_id: str) -> bool:
    """Remove a file the user took out of the composer again; ``False`` when there is none, or it was sent."""
    rows = [row for row in owned(db, user_id, [attachment_id]) if not row.messages]
    _remove(db, rows)
    return bool(rows)


def only_in(db: Session, conversation_id: int) -> list[models.ChatAttachment]:
    """The attachments no message outside this conversation shows (read before deleting it)."""
    attachment, message = models.ChatAttachment, models.ConversationMessage
    return (
        db.query(attachment)
        .filter(
            attachment.messages.any(message.conversation_id == conversation_id),
            ~attachment.messages.any(message.conversation_id != conversation_id),
        )
        .all()
    )


def of_parent_message(db: Session, conversation: models.Conversation) -> list[models.ChatAttachment]:
    """What was attached to the main chat message a thread was started from."""
    if conversation.parent_id is None or conversation.parent_message_id is None:
        return []
    message = db.get(models.ConversationMessage, conversation.parent_message_id)
    if message is None or message.conversation_id != conversation.parent_id:
        return []
    return [row for row in message.attachments if row.user_id == conversation.user_id]


def for_model(rows: Iterable[models.ChatAttachment]) -> tuple[MessageAttachment, ...]:
    """The attachments as a model call takes them."""
    return tuple(_for_model(row) for row in rows)


def _for_model(row: models.ChatAttachment) -> MessageAttachment:
    if row.kind == IMAGE:
        return MessageAttachment(row.name, image_path=image_store.resolve_path(row.path), mime_type=row.mime_type)
    text = f"File: {row.name}\n\n{row.text or ''}"
    scan = prompt_injection.scan_text(text)
    return MessageAttachment(row.name, document=prompt_injection.spotlight(TOOL_ID, text, scan), rules=scan.rules)


def names_note(names: Iterable[str]) -> str:
    """The files of a message on one line, for a reader that gets only its text; empty without any."""
    listed = ", ".join(f"“{name}”" for name in names)
    return f"(Attached: {listed})" if listed else ""
