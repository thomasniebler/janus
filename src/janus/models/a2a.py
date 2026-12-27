"""Owner-scoped registry of remote A2A (Agent2Agent protocol) agents (JAN-404)."""

from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String, Text

from janus import database
from janus.time_utils import utcnow


class A2AAgent(database.Base):
    """A remote agent the user registered; Janus may ask it for help from chat.

    ``card`` keeps the bounded subset of the agent card Janus uses (name,
    description, skills, protocol version, JSON-RPC URL); ``encrypted_token`` is
    an optional bearer token, Fernet-encrypted and never returned by the API.

    An agent with ``peer_id`` is reached the other way round: it is a paired Janus that nobody can call from
    outside, so it holds a connection to this instance and collects its questions there. It has no URL, card or
    credential of its own.
    """

    __tablename__ = "a2a_agents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    #: The user's label for the agent (defaults to the card's name).
    name = Column(String(80), nullable=False)
    #: Base URL the agent card is fetched from (``<base>/.well-known/agent-card.json``).
    base_url = Column(String(2048), nullable=False)
    enabled = Column(Boolean, default=False, server_default="0", nullable=False)
    card = Column(JSON, nullable=True)
    #: The JSON-RPC endpoint from the card, validated like the base URL.
    rpc_url = Column(String(2048), nullable=True)
    encrypted_token = Column(Text, nullable=True)
    #: Pairing secret of a Janus peer (``A2APeer`` on the other instance), Fernet-encrypted. Janus exchanges it for
    #: short-lived bearer tokens itself; it is never returned by the API and never combined with ``encrypted_token``.
    encrypted_pairing_secret = Column(Text, nullable=True)
    #: The cached short-lived bearer token from the last exchange, Fernet-encrypted, and when it stops being valid.
    encrypted_access_token = Column(Text, nullable=True)
    access_token_expires_at = Column(DateTime, nullable=True)
    last_error = Column(Text, nullable=True)
    last_checked_at = Column(DateTime, nullable=True)
    #: The ``A2APeer`` whose connection carries the questions (no foreign key: the two tables point at each other,
    #: and SQLite would not enforce it; ``a2a_peer_service.delete_peer`` removes the agent).
    peer_id = Column(Integer, nullable=True, unique=True, index=True)
    #: When the connection last worked: the peer's last poll here, or this instance's last poll of the agent.
    connection_seen_at = Column(DateTime, nullable=True)
    #: Why this instance's own connection to the agent does not work at the moment.
    connection_error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class A2APeer(database.Base):
    """Another Janus instance (or A2A client) the owner lets ask this instance questions over A2A.

    The pairing secret is shown once and stored only as its SHA-256; the peer trades it for short-lived bearer
    tokens (``A2APeerToken``). ``allowed_tool_ids`` is the whole of what a peer's question may read: empty means
    nothing is shared, and the peer's runs are read-only and clamped by the owner's unattended tool policy.
    """

    __tablename__ = "a2a_peers"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(80), nullable=False)
    secret_hash = Column(String(64), nullable=False, unique=True, index=True)
    #: First characters of the secret, so the owner can tell peers apart; not enough to use it.
    secret_prefix = Column(String(16), nullable=False)
    enabled = Column(Boolean, default=True, server_default="1", nullable=False)
    allowed_tool_ids = Column(JSON, nullable=False, default=list)
    #: The highest answer tier the peer gets without the owner's approval: ``none``, ``existence``, ``pointer``
    #: or ``full`` (``A2APeerQuestion`` holds anything above it until the owner decides).
    auto_tier = Column(String(16), nullable=False, default="pointer", server_default="pointer")
    #: Set when the peer asks over the connection this instance holds to that ``A2AAgent``. Its secret was never
    #: shown, so it cannot call in; the remote agent's settings manage it.
    agent_id = Column(Integer, nullable=True, unique=True, index=True)
    last_token_at = Column(DateTime, nullable=True)
    last_request_at = Column(DateTime, nullable=True)
    request_count = Column(Integer, default=0, server_default="0", nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class A2APeerToken(database.Base):
    """One issued short-lived bearer token of a peer, kept only as its SHA-256 until it expires."""

    __tablename__ = "a2a_peer_tokens"

    id = Column(Integer, primary_key=True, index=True)
    peer_id = Column(Integer, ForeignKey("a2a_peers.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime, nullable=False, index=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class A2APeerQuestion(database.Base):
    """One question a peer asked, what its run found, and what the owner let leave the instance.

    ``status``: ``working`` (the run has not finished), ``awaiting_approval`` (``draft`` waits for the owner),
    ``answered`` (``answer`` was sent), ``declined``, ``expired`` (no decision before ``expires_at``) or
    ``failed``. ``has_context`` and ``pointer`` are the structured low tiers; the peer sees them only up to
    the peer's ``auto_tier`` at the time of asking (``auto_tier``).
    """

    __tablename__ = "a2a_peer_questions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    peer_id = Column(Integer, ForeignKey("a2a_peers.id", ondelete="CASCADE"), nullable=False, index=True)
    #: The ``RuntimeDelegation`` that runs the question; also the A2A task id the peer polls.
    delegation_id = Column(String, nullable=False, unique=True, index=True)
    question = Column(Text, nullable=False)
    auto_tier = Column(String(16), nullable=False)
    status = Column(String(24), nullable=False, default="working", index=True)
    has_context = Column(Boolean, nullable=True)
    pointer = Column(String(300), nullable=True)
    draft = Column(Text, nullable=True)
    answer = Column(Text, nullable=True)
    #: For a question collected over a connection: the asking instance's id for it, and the state it last got.
    remote_id = Column(String(64), nullable=True, index=True)
    remote_state = Column(String(24), nullable=True)
    expires_at = Column(DateTime, nullable=False)
    decided_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class A2APendingAnswer(database.Base):
    """A question this instance asked a remote agent that is still waiting (e.g. for that agent's owner).

    The trigger worker's tick checks it again (``next_check_at``) until the task ends or ``give_up_at`` passes,
    then delivers the outcome as an unread Janus conversation.
    """

    __tablename__ = "a2a_pending_answers"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_id = Column(Integer, ForeignKey("a2a_agents.id", ondelete="CASCADE"), nullable=False, index=True)
    remote_task_id = Column(String(200), nullable=False)
    prompt = Column(Text, nullable=False)
    conversation_id = Column(Integer, nullable=True)
    status = Column(String(16), nullable=False, default="pending", index=True)
    next_check_at = Column(DateTime, nullable=False, index=True)
    give_up_at = Column(DateTime, nullable=False)
    last_error = Column(Text, nullable=True)
    delivered_conversation_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class A2AConnectionQuestion(database.Base):
    """A question of this instance's owner that waits here until the connected peer collects and answers it.

    ``state`` is ``queued`` until the peer confirms it has the question, then the A2A task state the peer reports.
    """

    __tablename__ = "a2a_connection_questions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    peer_id = Column(Integer, ForeignKey("a2a_peers.id", ondelete="CASCADE"), nullable=False, index=True)
    #: The id both instances use for the question (random, so it cannot be guessed or reused).
    question_id = Column(String(64), nullable=False, unique=True, index=True)
    question = Column(Text, nullable=False)
    state = Column(String(24), nullable=False, default="queued", index=True)
    text = Column(Text, nullable=True)
    expires_at = Column(DateTime, nullable=False, index=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


__all__ = ["A2AAgent", "A2AConnectionQuestion", "A2APendingAnswer", "A2APeer", "A2APeerQuestion", "A2APeerToken"]
