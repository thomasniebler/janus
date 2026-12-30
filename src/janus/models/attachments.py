"""The images and documents a user attaches to chat messages.

The bytes live in files beside the generated images (``services/chat_attachments.py``); this table
holds their metadata and a document's text.
"""

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Table, Text, func
from sqlalchemy.orm import deferred, relationship

from janus import database
from janus.time_utils import utcnow

#: Which messages show an attachment: more than one once a message was passed on to a thread.
message_attachments = Table(
    "conversation_message_attachments",
    database.Base.metadata,
    Column("message_id", Integer, ForeignKey("conversation_messages.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "attachment_id", String(64), ForeignKey("chat_attachments.id", ondelete="CASCADE"), primary_key=True, index=True
    ),
)


class ChatAttachment(database.Base):
    """One image or document the user attached to a chat message, or is about to send."""

    __tablename__ = "chat_attachments"

    #: Public, URL-safe id used in ``/api/chat/attachments/<id>``.
    id = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    #: ``image`` (the model sees the picture) or ``document`` (it reads ``text``).
    kind = Column(String(16), nullable=False)
    name = Column(String(255), nullable=False)
    mime_type = Column(String, nullable=False)
    size_bytes = Column(Integer, nullable=False)
    #: Relative to ``image_storage_dir``: ``<user_id>/uploads/<id>.<ext>``.
    path = Column(String, nullable=False)
    #: A document's text as Markdown; ``NULL`` for an image. Loaded only when a model needs it.
    text = deferred(Column(Text, nullable=True))
    created_at = Column(DateTime, default=utcnow, server_default=func.now(), nullable=False)

    messages = relationship("ConversationMessage", secondary=message_attachments, back_populates="attachments")
