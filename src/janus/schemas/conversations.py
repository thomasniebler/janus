"""Response schemas for the messages of a conversation."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from janus import models


class ToolCallResponse(BaseModel):
    """One tool call of an assistant message (JAN-249).

    ``args`` are redacted (a JSON value, or cut JSON text when too long);
    ``result_preview`` is untrusted plain text for display only.
    """

    model_config = ConfigDict(from_attributes=True)

    call_id: str
    tool_id: str | None
    tool_name: str
    phase: str
    args: Any = None
    args_truncated: bool
    result_preview: str | None
    result_truncated: bool
    duration_ms: int | None
    #: The user's chat approval decision (JAN-254) for a confirmation-required call, else ``None``.
    approval: str | None = None


class UIBlockResponse(BaseModel):
    """One UI block of an assistant message (JAN-252).

    ``payload`` is the validated block exactly as streamed in ``__UI_BLOCK__``
    (``id``, ``version``, ``type`` and the type's fields); it is model output,
    rendered as text by the client.
    """

    model_config = ConfigDict(from_attributes=True)

    block_id: str
    block_type: str
    schema_version: int
    payload: dict[str, Any]
    #: When the user answered or skipped a ``replies`` block, and the option they chose (``None`` = skipped).
    answered_at: datetime | None = None
    answer: str | None = None


class AttachmentResponse(BaseModel):
    """A file the user attached to a chat message; its content is at ``/api/chat/attachments/<id>``."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    #: The web client shows an ``image`` and links a ``document``.
    kind: Literal["image", "document"]
    name: str
    mime_type: str
    size_bytes: int


class MessageResponse(BaseModel):
    """Response schema for a single conversation message."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    #: Where in ``content`` each note before a tool call ends, in UTF-16 code units; ``None`` without any.
    step_ends: list[int] | None = None
    created_at: datetime
    tool_calls: list[ToolCallResponse] = []
    ui_blocks: list[UIBlockResponse] = []
    attachments: list[AttachmentResponse] = []


class ThreadReport(BaseModel):
    """A message of a thread as the main chat shows it."""

    message_id: int
    content: str
    #: Whether ``content`` is only the start of it.
    is_cut: bool
    #: As in :class:`MessageResponse`; may point past a cut ``content``.
    step_ends: list[int] | None = None
    created_at: datetime
    ui_blocks: list[UIBlockResponse]

    @classmethod
    def of(cls, message: models.ConversationMessage, limit: int) -> "ThreadReport":
        """The first ``limit`` characters of ``message`` with its UI blocks."""
        return cls(
            message_id=message.id,
            content=message.content[:limit],
            is_cut=len(message.content) > limit,
            step_ends=message.step_ends,
            created_at=message.created_at,
            ui_blocks=[UIBlockResponse.model_validate(block) for block in message.ui_blocks],
        )


class ThreadSteps(BaseModel):
    """How Janus goes about a thread's work; plain text it wrote itself."""

    approach: str
    steps: list[str]
    #: How many steps are finished, counted from the first; the next one is current.
    done: int


class ThreadTodo(BaseModel):
    """The local task a thread is linked to."""

    id: int
    title: str
    done: bool

    @classmethod
    def of(cls, task: models.PlannerTask) -> "ThreadTodo":
        """The task as the chat shows it."""
        return cls(id=task.id, title=task.title, done=task.status == models.TaskStatus.DONE)


class Handover(BaseModel):
    """Words of the user that went from the main chat into a thread."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    thread_id: int
    text: str
