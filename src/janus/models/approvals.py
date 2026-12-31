"""Tool calls that wait for the user's Approve / Deny (``services/chat_approvals.py``)."""

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, func

from janus import database
from janus.time_utils import utcnow


class ChatApproval(database.Base):
    """One tool call Janus may only run once the user approves it; it stays until they answer, also over a restart.

    The row goes once the call ran or was declined and the conversation knows.
    """

    __tablename__ = "chat_approvals"
    # Devices remember the ids they announced, so no later approval may get one of them.
    __table_args__ = {"sqlite_autoincrement": True}

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    #: The call as the chat's tool events and its ``conversation_tool_calls`` row name it.
    call_id = Column(String(64), nullable=False)
    tool_id = Column(String(200), nullable=False)
    tool_name = Column(String(200), nullable=False)
    #: What the approval card says.
    display_name = Column(String(200), nullable=False)
    risk_level = Column(String(16), nullable=False)
    reason = Column(Text, nullable=False)
    #: The call's exact arguments as Fernet-encrypted JSON: they can hold a whole mail.
    args_encrypted = Column(Text, nullable=False)
    #: ``chat_approvals.WAITING``, ``RUNNING``, ``RAN`` or ``DENIED``.
    status = Column(String(16), nullable=False)
    #: What the tool answered, as the model gets to see it; set with ``RAN``.
    result = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow, server_default=func.now(), nullable=False)
