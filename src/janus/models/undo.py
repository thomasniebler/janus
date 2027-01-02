"""What a chat tool call changed, kept for a short while so the user can take it back (``services/tool_undo.py``)."""

from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String, func

from janus import database
from janus.time_utils import utcnow


class ToolUndo(database.Base):
    """One tool call of a chat that can still be undone, with what its inverse needs."""

    __tablename__ = "tool_undos"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=True, index=True)
    #: The call as the chat's tool events and its ``conversation_tool_calls`` row name it.
    call_id = Column(String(64), nullable=False, unique=True, index=True)
    tool_name = Column(String(200), nullable=False)
    #: Which inverse applies: a ``tool_undo`` kind such as ``task_created``.
    kind = Column(String(32), nullable=False)
    #: What the inverse needs: ids and the values from before the call. Never sent by the API.
    payload = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=utcnow, server_default=func.now(), nullable=False)
    #: After this the button is gone and the call stays as it is.
    expires_at = Column(DateTime, nullable=False)
    undone_at = Column(DateTime, nullable=True)
    #: The conversation's model has heard that the call was undone.
    told = Column(Boolean, nullable=False, default=False, server_default="0")
