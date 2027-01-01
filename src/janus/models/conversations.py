"""Chat conversations with their messages, per-message tool calls (JAN-249) and UI blocks (JAN-252)."""

import enum

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import relationship

from janus import database
from janus.time_utils import utcnow


class MessageRole(str, enum.Enum):
    """Role of a participant in a conversation message."""

    USER = "user"
    ASSISTANT = "assistant"


class ConversationOrigin(str, enum.Enum):
    """Who started a conversation (JAN-319)."""

    #: The user opened it (the chat UI, the iOS app, the REST API).
    USER = "user"
    #: An unattended run started it with the ``start_conversation`` tool.
    JANUS = "janus"


class Conversation(database.Base):
    """Database model for a persisted chat conversation."""

    __tablename__ = "conversations"
    __table_args__ = (
        # One main chat per user, also when two requests create it at once.
        Index(
            "uq_conversations_main_per_user",
            "user_id",
            unique=True,
            sqlite_where=text("is_main = 1"),
            postgresql_where=text("is_main"),
        ),
        # A task belongs to one thread at most.
        Index("uq_conversations_planner_task_id", "planner_task_id", unique=True),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String, nullable=True)
    #: :class:`ConversationOrigin` value; ``janus`` for a conversation an unattended run started (JAN-319).
    origin = Column(String(16), nullable=False, default=ConversationOrigin.USER.value, server_default="user")
    #: The durable ``RuntimeTrigger.trigger_id`` of the run that started a ``janus`` conversation, else ``NULL``.
    origin_trigger_id = Column(String, nullable=True, index=True)
    #: ``True`` from when Janus starts the conversation until its owner first opens it (JAN-319).
    unread = Column(Boolean, nullable=False, default=False, server_default="0")
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)
    #: The ``updated_at`` the nightly memory review has read up to; only then is the chat known outside itself.
    reviewed_at = Column(DateTime, nullable=True)
    #: The user's one main chat, from which threads are started (``services/chat_threads.py``).
    is_main = Column(Boolean, nullable=False, default=False, server_default="0")
    #: The main chat a thread belongs to; ``NULL`` for the main chat itself and for a chat outside it.
    parent_id = Column(
        Integer,
        ForeignKey("conversations.id", name="fk_conversations_parent_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    #: The user's message in the main chat a thread was started from; the id stays when the message is gone.
    parent_message_id = Column(Integer, nullable=True)
    #: The task Janus wrote for a thread it started. Never stored as a message: the user did not write it.
    brief = Column(Text, nullable=True)
    #: How Janus goes about a thread's work and which steps are done (``services/work_steps.py``).
    work_steps = Column(JSON, nullable=True)
    #: The thread's message the main chat shows: what Janus opened it with, or its newest reply nobody watched.
    reported_message_id = Column(Integer, nullable=True)
    #: When the thread was marked as done; a new message in it reopens it.
    done_at = Column(DateTime, nullable=True)
    #: Whether Janus closed it by itself, so the main chat says so and offers Undo.
    done_by_janus = Column(Boolean, nullable=False, default=False, server_default="0")
    #: The user's local task this thread works on; both close together (``services/thread_todos.py``).
    planner_task_id = Column(Integer, nullable=True)
    #: The topic this thread is about (``services/topic_links.py``).
    topic_id = Column(
        Integer,
        ForeignKey("tracked_topics.id", name="fk_conversations_topic_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    #: The task was ticked off while the thread still worked: the user is asked whether to stop it.
    close_asked = Column(Boolean, nullable=False, default=False, server_default="0")
    #: The condensed older part of a main chat, up to and including message ``summary_until_id``.
    summary = Column(Text, nullable=True)
    summary_until_id = Column(Integer, nullable=True)
    #: When its owner last looked at the main chat; what came later is shown as new (``services/chat_episodes.py``).
    seen_at = Column(DateTime, nullable=True)

    messages = relationship(
        "ConversationMessage",
        back_populates="conversation",
        order_by="ConversationMessage.created_at",
        cascade="all, delete-orphan",
    )
    # No delete cascade on purpose: a delegation is its child task's durable
    # record, so deleting the conversation only nulls the back-link (the ORM's
    # default one-to-many behavior) instead of erasing the child's history.
    delegations = relationship("RuntimeDelegation", back_populates="conversation")
    handovers = relationship("ChatHandover", back_populates="thread", cascade="all, delete-orphan")
    user = relationship("User")
    topic = relationship("TrackedTopic")


class ConversationMessage(database.Base):
    """Database model for a single message within a conversation."""

    __tablename__ = "conversation_messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False, index=True)
    role = Column(Enum(MessageRole), nullable=False)
    content = Column(Text, nullable=False)
    #: Where in ``content`` each note before a tool call ends (``plan_step_events.StepTextEnds``); NULL without any.
    step_ends = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    conversation = relationship("Conversation", back_populates="messages")
    tool_calls = relationship(
        "ConversationToolCall",
        back_populates="message",
        order_by="ConversationToolCall.position",
        cascade="all, delete-orphan",
    )
    ui_blocks = relationship(
        "ConversationUIBlock",
        back_populates="message",
        order_by="ConversationUIBlock.position",
        cascade="all, delete-orphan",
    )
    #: What the user attached to it (``services/chat_attachments.py``).
    attachments = relationship(
        "ChatAttachment",
        secondary="conversation_message_attachments",
        back_populates="messages",
        order_by="ChatAttachment.created_at",
    )


class ConversationToolCall(database.Base):
    """One tool call of an assistant chat message, as streamed in its last ``__TOOL_EVENT__`` (JAN-249).

    ``args`` are redacted and ``result_preview`` is untrusted, truncated text;
    see ``services/tool_call_events.py``. ``model_args`` and ``model_output``
    keep what the model saw of the call (larger caps, never sent by the API),
    so later turns can replay it (``services/chat_history.py``).
    """

    __tablename__ = "conversation_tool_calls"

    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(Integer, ForeignKey("conversation_messages.id", ondelete="CASCADE"), nullable=False, index=True)
    position = Column(Integer, nullable=False)
    call_id = Column(String, nullable=False)
    tool_id = Column(String, nullable=True)
    tool_name = Column(String, nullable=False)
    phase = Column(String, nullable=False)
    args = Column(JSON, nullable=True)
    args_truncated = Column(Boolean, default=False, server_default="0", nullable=False)
    result_preview = Column(Text, nullable=True)
    result_truncated = Column(Boolean, default=False, server_default="0", nullable=False)
    duration_ms = Column(Integer, nullable=True)
    approval = Column(String, nullable=True)  # JAN-254 chat approval decision; NULL when none was asked
    model_args = Column(JSON, nullable=True)  # redacted arguments as replayed to the model; NULL on older rows
    model_output = Column(Text, nullable=True)  # the answer as the model saw it (spotlighted); NULL on older rows
    created_at = Column(DateTime, default=utcnow, server_default=func.now(), nullable=False)

    message = relationship("ConversationMessage", back_populates="tool_calls")


class ConversationUIBlock(database.Base):
    """One validated UI block an assistant chat message rendered (JAN-252, ``services/ui_blocks.py``)."""

    __tablename__ = "conversation_ui_blocks"

    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(Integer, ForeignKey("conversation_messages.id", ondelete="CASCADE"), nullable=False, index=True)
    position = Column(Integer, nullable=False)
    block_id = Column(String, nullable=False)
    block_type = Column(String, nullable=False)
    schema_version = Column(Integer, nullable=False)
    payload = Column(JSON, nullable=False)  # the block as streamed in __UI_BLOCK__ (at most 8 KB)
    #: When the user answered or skipped a ``replies`` block (``services/chat_questions.py``).
    answered_at = Column(DateTime, nullable=True)
    #: The option they chose; ``NULL`` with ``answered_at`` set means skipped.
    answer = Column(String, nullable=True)
    created_at = Column(DateTime, default=utcnow, server_default=func.now(), nullable=False)

    message = relationship("ConversationMessage", back_populates="ui_blocks")


class ChatHandover(database.Base):
    """A part of a main chat message that Janus passed on to a thread (``services/thread_handovers.py``)."""

    __tablename__ = "chat_handovers"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    thread_id = Column(Integer, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    #: The user's own words, exactly as they stood in the main chat.
    text = Column(Text, nullable=False)
    #: Whether the thread was already working when it got them: then they joined that reply.
    joined = Column(Boolean, nullable=False, default=False, server_default="0")
    #: Whether they reopened a thread that was done.
    reopened = Column(Boolean, nullable=False, default=False, server_default="0")
    #: When the user took them out of this thread again.
    moved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    thread = relationship("Conversation", back_populates="handovers")


class ChatEpisode(database.Base):
    """Finished work as one line of memory: a done thread, or a finished subject of the main chat.

    The line stands for its original in the chat and in what the model is told, and fades from both
    (``services/chat_episodes.py``). The original messages are never touched.
    """

    __tablename__ = "chat_episodes"
    __table_args__ = (
        # One line per thread (``first_message_id`` 0) and per place in the main chat.
        Index("uq_chat_episodes_place", "conversation_id", "first_message_id", unique=True),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    #: ``thread``: ``conversation_id`` is the done thread. ``section``: it is the main chat, with a message range.
    kind = Column(String(16), nullable=False)
    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    #: The first and last message of a section; 0 for a thread, which is the original as a whole.
    first_message_id = Column(Integer, nullable=False, default=0, server_default="0")
    last_message_id = Column(Integer, nullable=False, default=0, server_default="0")
    title = Column(String, nullable=False)
    #: The outcome on one line. Model output about text that can quote mail or web pages: untrusted.
    result = Column(Text, nullable=False, default="", server_default="")
    #: ``preview``: the start of the last reply stands in until the utility model wrote the line (``model``).
    result_by = Column(String(8), nullable=False, default="preview", server_default="preview")
    happened_at = Column(DateTime, nullable=False)
    #: When the original was last opened, by Janus or the user; that starts the fading again.
    recalled_at = Column(DateTime, nullable=True)
    recall_count = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime, default=utcnow, nullable=False)


class JanusNote(database.Base):
    """Something the Secretary wants to say that can wait: collected, then delivered together once a day."""

    __tablename__ = "janus_notes"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String, nullable=False)
    message = Column(Text, nullable=False)
    #: The answers offered as buttons under it; ``NULL`` on older rows.
    options = Column(JSON, nullable=True)
    #: The ``RuntimeTrigger.trigger_id`` of the run that wrote it.
    trigger_id = Column(String, nullable=False, index=True)
    #: The conversation it was delivered in; the id stays when that conversation is deleted.
    conversation_id = Column(Integer, nullable=True)
    delivered_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class ThreadReply(database.Base):
    """A reply Janus still owes in a thread nobody has open; the row goes once the reply is there.

    What waits and what runs outlives the process this way: after a restart the replies are picked up again.
    """

    __tablename__ = "thread_replies"

    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    queued_at = Column(DateTime, default=utcnow, nullable=False)
    #: How often a reply was begun; one that was cut off twice is left to the user.
    attempts = Column(Integer, default=0, server_default="0", nullable=False)
