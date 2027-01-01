"""What the API says about tool calls that can be undone."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ToolUndoInfo(BaseModel):
    """One chat tool call the user can still take back, or has just taken back."""

    model_config = ConfigDict(from_attributes=True)

    call_id: str
    tool_name: str
    #: ``task_created``, ``event_changed``, ``mail_filed`` or ``fact_remembered``.
    kind: str
    expires_at: datetime
    undone_at: datetime | None = None
