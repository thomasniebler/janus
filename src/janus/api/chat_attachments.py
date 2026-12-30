"""Files the user attaches to chat messages: upload one before sending, show it, take it back.

Ownership and storage live in ``services/chat_attachments.py``; a foreign, missing or malformed id answers the same
``404``.
"""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.schemas.conversations import AttachmentResponse
from janus.services import chat_attachments, image_store

router = APIRouter(prefix="/api/chat/attachments", tags=["conversations"])


@router.post("", response_model=AttachmentResponse, status_code=status.HTTP_201_CREATED)
def upload_attachment(
    file: UploadFile = File(...),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Uploads one image or document for a chat message that is sent later; unsent files go after a day.

    A plain ``def`` route, so FastAPI reads the document in its thread pool instead of on the event loop.
    """
    data = file.file.read(chat_attachments.MAX_UPLOAD_BYTES + 1)
    if len(data) > chat_attachments.MAX_UPLOAD_BYTES:
        limit = chat_attachments.MAX_UPLOAD_BYTES // (1024 * 1024)
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail=f"The file is larger than {limit} MB.")
    try:
        return chat_attachments.store(db, user.id, filename=file.filename, mime_type=file.content_type, data=data)
    except chat_attachments.AttachmentError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)) from error
    except image_store.ImageStorageFull as error:
        raise HTTPException(status.HTTP_507_INSUFFICIENT_STORAGE, detail=f"Not attached: {error}.") from error


@router.get("/{attachment_id}", response_class=FileResponse)
def get_attachment(
    attachment_id: str,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Returns one of the current user's files: an image to show, a document as a download."""
    rows = chat_attachments.owned(db, user.id, [attachment_id])
    path = image_store.resolve_path(rows[0].path) if rows else None
    if path is None or not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="File not found.")
    row = rows[0]
    return FileResponse(
        path,
        media_type=row.mime_type,
        filename=row.name,
        # Never inline for a document: an HTML file would run on Janus's own origin.
        content_disposition_type="inline" if row.kind == chat_attachments.IMAGE else "attachment",
        # Never cached, as for generated images: a copy would outlive the logout and the chat's deletion.
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_attachment(
    attachment_id: str,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Removes a file that was not sent yet."""
    if not chat_attachments.delete_unsent(db, user.id, attachment_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="File not found.")
