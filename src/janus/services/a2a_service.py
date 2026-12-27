"""The owner-scoped registry of remote A2A agents (JAN-404).

A user registers a remote agent by its base URL and a label of their own;
Janus fetches its agent card (``a2a_client.fetch_card``) and keeps a bounded
copy. An agent is offered to chat only once its card was fetched and the user
switched it on (``enabled``, off by default). An optional bearer token is stored
Fernet-encrypted and never returned, and is only ever sent to the agent URL's own
origin: a card that names a JSON-RPC endpoint on another host gets no token.
Deleting an agent also drops its tool policy.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Callable
from datetime import timedelta
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy.orm import Session

from janus import models, security, time_utils
from janus.services import a2a_client, a2a_connection_service, a2a_peer_service
from janus.services.mcp_metadata import REMOTE_AGENT_TOOL_ID_PREFIX as A2A_TOOL_ID_PREFIX

MAX_NAME_CHARS = 80
MAX_TOKEN_CHARS = 8192


def tool_id(agent_id: int) -> str:
    """Return the registry id of one agent's tool."""
    return f"{A2A_TOOL_ID_PREFIX}{agent_id}"


def _origin(url: str) -> str:
    """Scheme, host and port of ``url`` (both URLs are already normalized by ``validate_url``)."""
    parts = urlsplit(url)
    netloc = parts.netloc.lower().removesuffix({"https": ":443", "http": ":80"}.get(parts.scheme, ""))
    return f"{parts.scheme}://{netloc}"


def _is_loopback(url: str) -> bool:
    host = urlsplit(url).hostname or ""
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _endpoint_problem(agent: models.A2AAgent) -> str | None:
    """Why the endpoint the card names cannot be used for this agent, or ``None``."""
    if not agent.rpc_url or _origin(agent.rpc_url) == _origin(agent.base_url):
        return None
    has_credential = bool(agent.encrypted_token or agent.encrypted_pairing_secret)
    # Without a credential another public host is fine; this machine instead of the agent's never is.
    if not has_credential and (_is_loopback(agent.base_url) or not _is_loopback(agent.rpc_url)):
        return None
    expected = _origin(agent.base_url)
    problem = f"the agent card points to {_origin(agent.rpc_url)}, not the agent URL's host {expected}"
    if has_credential:
        # The card chose the endpoint; the user's token was given for the agent URL's host only.
        problem += "; Janus sends the saved token only to that host"
    return f"{problem}. If the agent is another Janus, set JANUS_BASE_URL to {expected} there and restart it"


def _clean_name(name: str) -> str:
    cleaned = " ".join(str(name or "").split())
    if not cleaned:
        raise a2a_client.A2AError("give the agent a name")
    if len(cleaned) > MAX_NAME_CHARS:
        raise a2a_client.A2AError(f"the name is longer than {MAX_NAME_CHARS} characters")
    return cleaned


def _clean_token(token: str) -> str:
    value = token.strip()
    if not value or len(value) > MAX_TOKEN_CHARS or any(not (32 < ord(c) < 127) for c in value):
        raise a2a_client.A2AError("the token must be one line of printable ASCII without spaces")
    return value


class A2AService:
    """CRUD, card refresh, and asking for one user's remote agents."""

    def __init__(self, db: Session):
        """Bind the service to a database session."""
        self.db = db

    def list_agents(self, user: models.User) -> list[models.A2AAgent]:
        """Return the user's agents, oldest first."""
        return (
            self.db.query(models.A2AAgent).filter(models.A2AAgent.user_id == user.id).order_by(models.A2AAgent.id).all()
        )

    def get_agent(self, user: models.User, agent_id: int) -> models.A2AAgent | None:
        """Return one of the user's agents, or ``None``."""
        return (
            self.db.query(models.A2AAgent)
            .filter(models.A2AAgent.user_id == user.id, models.A2AAgent.id == agent_id)
            .first()
        )

    def create_agent(
        self,
        user: models.User,
        *,
        name: str,
        base_url: str,
        token: str | None = None,
        pairing_secret: str | None = None,
    ) -> models.A2AAgent:
        """Register an agent (disabled) and check it: a failed card fetch or pairing is recorded, not raised."""
        if token and pairing_secret:
            raise a2a_client.A2AError("give either a bearer token or a pairing secret, not both")
        agent = models.A2AAgent(
            user_id=user.id,
            name=_clean_name(name),
            base_url=a2a_client.validate_url(base_url),
            enabled=False,
            encrypted_token=security.security_service.encrypt(_clean_token(token)) if token else None,
            encrypted_pairing_secret=(
                security.security_service.encrypt(_clean_token(pairing_secret)) if pairing_secret else None
            ),
        )
        self.refresh(agent)  # before the insert, so no write transaction is open during the requests
        self.db.add(agent)
        self.db.flush()
        return agent

    def update_agent(self, agent: models.A2AAgent, changes: dict[str, Any]) -> models.A2AAgent:
        """Apply a partial update: name, base URL (forgets the card), token, enabled."""
        if agent.peer_id is not None:
            return self._update_connected(agent, changes)
        old_url = agent.base_url
        if "name" in changes and changes["name"] is not None:
            agent.name = _clean_name(changes["name"])
        if changes.get("base_url"):
            new_url = a2a_client.validate_url(changes["base_url"])
            if new_url != agent.base_url:
                agent.base_url = new_url
                agent.card = agent.rpc_url = None
                agent.enabled = False
                # Credentials meant for the old host must not follow the URL to a new one.
                self._forget_credentials(agent)
        self._apply_credential(agent, changes)
        if "enabled" in changes and changes["enabled"] is not None:
            if changes["enabled"] and not agent.rpc_url:
                raise a2a_client.A2AError("fetch the agent card successfully before switching the agent on")
            if changes["enabled"]:
                problem = _endpoint_problem(agent)
                if problem:
                    raise a2a_client.A2AError(problem)
                if agent.encrypted_pairing_secret and not agent.encrypted_access_token:
                    self._exchange(agent)
                agent.last_error = None
            agent.enabled = bool(changes["enabled"])
        a2a_connection_service.follow_agent(self.db, agent, moved=agent.base_url != old_url)
        self.db.flush()
        return agent

    def _update_connected(self, agent: models.A2AAgent, changes: dict[str, Any]) -> models.A2AAgent:
        """Rename or switch an agent that is reached over its own connection; it has no address to change."""
        if set(changes) - {"name", "enabled"}:
            raise a2a_client.A2AError("this agent connects by itself; it has no address or credential here")
        if changes.get("name") is not None:
            agent.name = _clean_name(changes["name"])
        if changes.get("enabled") is not None:
            agent.enabled = bool(changes["enabled"])
        self.db.flush()
        return agent

    def _apply_credential(self, agent: models.A2AAgent, changes: dict[str, Any]) -> None:
        """Replace or remove the credential named in ``changes`` and check what that leaves."""
        if changes.get("token") and changes.get("pairing_secret"):
            raise a2a_client.A2AError("give either a bearer token or a pairing secret, not both")
        if "token" in changes:
            token = changes["token"]
            agent.encrypted_token = security.security_service.encrypt(_clean_token(token)) if token else None
            if token:  # a static token replaces a pairing
                self._forget_pairing(agent)
        if "pairing_secret" in changes:
            secret = changes["pairing_secret"]
            self._forget_pairing(agent)
            if secret:
                agent.encrypted_pairing_secret = security.security_service.encrypt(_clean_token(secret))
                agent.encrypted_token = None
        if changes.get("token") or changes.get("pairing_secret"):
            self._check_new_credential(agent)
        elif agent.rpc_url and ("token" in changes or "pairing_secret" in changes):  # a credential was removed
            agent.last_error = _endpoint_problem(agent)

    def _check_new_credential(self, agent: models.A2AAgent) -> None:
        """Check a replaced credential: a refused pairing secret raises, so the old credential stays."""
        if agent.encrypted_pairing_secret:
            self._exchange(agent)
        if not agent.rpc_url:
            self.refresh(agent)
            return
        agent.last_error = _endpoint_problem(agent)
        if agent.last_error:
            agent.enabled = False

    @staticmethod
    def _forget_pairing(agent: models.A2AAgent) -> None:
        agent.encrypted_pairing_secret = agent.encrypted_access_token = agent.access_token_expires_at = None

    def _forget_credentials(self, agent: models.A2AAgent) -> None:
        agent.encrypted_token = None
        self._forget_pairing(agent)

    def refresh(self, agent: models.A2AAgent) -> models.A2AAgent:
        """Fetch the agent card again and test the pairing; on failure switch the agent off and record why."""
        if agent.peer_id is not None:  # reached over its own connection: there is no card
            return agent
        agent.last_checked_at = time_utils.utcnow()
        try:
            card = a2a_client.fetch_card(agent.base_url)
        except a2a_client.A2AError as exc:
            agent.last_error = str(exc)
            agent.enabled = False
            agent.card = agent.rpc_url = None
        else:
            agent.card = card.as_json()
            agent.rpc_url = card.rpc_url
            agent.last_error = _endpoint_problem(agent)
            if agent.last_error is None and agent.encrypted_pairing_secret:
                try:
                    self._exchange(agent)
                except a2a_client.A2AError as exc:
                    agent.last_error = str(exc)
                    agent.encrypted_access_token = agent.access_token_expires_at = None  # switching on tests again
            if agent.last_error:
                agent.enabled = False
        self.db.flush()
        return agent

    def delete_agent(self, agent: models.A2AAgent) -> None:
        """Delete the agent, its tool policy, and the peer that asks over the connection to it."""
        inbound = a2a_connection_service.inbound_peer(self.db, agent)
        if inbound is not None:
            a2a_peer_service.delete_peer(self.db, inbound)
        self.db.query(models.ToolPolicy).filter(
            models.ToolPolicy.user_id == agent.user_id, models.ToolPolicy.tool_id == tool_id(agent.id)
        ).delete(synchronize_session=False)
        self.db.query(models.A2APendingAnswer).filter(models.A2APendingAnswer.agent_id == agent.id).delete(
            synchronize_session=False
        )
        self.db.delete(agent)
        self.db.flush()

    def ask(self, agent: models.A2AAgent, prompt: str) -> a2a_client.AgentAnswer:
        """Ask the agent; raises :class:`a2a_client.A2AError` when it is off, unchecked, or fails."""
        if agent.peer_id is not None:
            return a2a_connection_service.ask(self.db, agent, prompt)
        return self._with_client(agent, lambda client: client.ask(prompt))

    def check(self, agent: models.A2AAgent, task_id: str) -> a2a_client.AgentAnswer:
        """Read the current state of a task this instance started earlier (for answers that arrive later)."""
        if agent.peer_id is not None:
            return a2a_connection_service.check(self.db, agent, task_id)
        return self._with_client(agent, lambda client: client.check(task_id))

    def poll_connection(self, agent: models.A2AAgent, body: dict[str, Any]) -> list[Any]:
        """Report answers to a paired Janus and collect the questions waiting for this instance there."""
        if not agent.encrypted_pairing_secret:
            raise a2a_client.A2AError("the connection needs a pairing secret")
        base_url = agent.base_url
        token = self._bearer(agent) or ""
        self.db.commit()  # the request is held for a while: no transaction may stay open meanwhile
        try:
            return a2a_client.poll_connection(base_url, token, body)
        except a2a_client.A2AAuthError:
            token = self._bearer(agent, force=True) or ""
            self.db.commit()
            return a2a_client.poll_connection(base_url, token, body)

    def _with_client(
        self, agent: models.A2AAgent, call: Callable[[a2a_client.A2AClient], a2a_client.AgentAnswer]
    ) -> a2a_client.AgentAnswer:
        if not agent.enabled or not agent.rpc_url:
            raise a2a_client.A2AError("the agent is switched off")
        problem = _endpoint_problem(agent)
        if problem:
            raise a2a_client.A2AError(problem)
        protocol_version = str((agent.card or {}).get("protocol_version") or "")
        try:
            return call(a2a_client.A2AClient(agent.rpc_url, protocol_version, token=self._bearer(agent)))
        except a2a_client.A2AAuthError:
            if not agent.encrypted_pairing_secret:
                raise
            # The cached token was revoked or ended early (clock skew, a rotated secret): one fresh exchange.
            token = self._bearer(agent, force=True)
            return call(a2a_client.A2AClient(agent.rpc_url, protocol_version, token=token))

    def _bearer(self, agent: models.A2AAgent, *, force: bool = False) -> str | None:
        """Return the bearer token to send: the static one, or a paired agent's cached one, renewed when needed."""
        crypto = security.security_service
        if not agent.encrypted_pairing_secret:
            return crypto.decrypt(agent.encrypted_token) if agent.encrypted_token else None
        now = time_utils.utcnow().replace(tzinfo=None)
        expires_at = agent.access_token_expires_at
        margin = timedelta(seconds=a2a_client.TOKEN_REFRESH_MARGIN_SECONDS)
        if not force and agent.encrypted_access_token and expires_at is not None and expires_at - margin > now:
            return crypto.decrypt(agent.encrypted_access_token)
        token = self._exchange(agent)
        self.db.commit()  # keep the token for the next question; only this agent row changed
        return token

    @staticmethod
    def _exchange(agent: models.A2AAgent) -> str:
        """Trade the pairing secret for a fresh bearer token and cache it on the agent (the caller commits)."""
        crypto = security.security_service
        token, ttl = a2a_client.exchange_pairing_secret(agent.base_url, crypto.decrypt(agent.encrypted_pairing_secret))
        agent.encrypted_access_token = crypto.encrypt(token)
        agent.access_token_expires_at = time_utils.utcnow().replace(tzinfo=None) + timedelta(seconds=ttl)
        return token

    def delete_all_for_user(self, user_id: int) -> None:
        """Delete a user's agents and their tokens: SQLite does not cascade, and a reused id must not inherit them."""
        agent_ids = [row.id for row in self.db.query(models.A2AAgent.id).filter(models.A2AAgent.user_id == user_id)]
        if agent_ids:
            self.db.query(models.ToolPolicy).filter(
                models.ToolPolicy.user_id == user_id, models.ToolPolicy.tool_id.in_([tool_id(i) for i in agent_ids])
            ).delete(synchronize_session=False)
        self.db.query(models.A2APendingAnswer).filter(models.A2APendingAnswer.user_id == user_id).delete(
            synchronize_session=False
        )
        self.db.query(models.A2AAgent).filter(models.A2AAgent.user_id == user_id).delete(synchronize_session=False)
        a2a_peer_service.delete_all_for_user(self.db, user_id)  # peers that may ask this user's instance

    def offered_agents(self, user: models.User) -> list[models.A2AAgent]:
        """Agents chat may use: switched on, and with a fetched card or a connection of their own."""
        return [agent for agent in self.list_agents(user) if agent.enabled and (agent.rpc_url or agent.peer_id)]


__all__ = ["A2A_TOOL_ID_PREFIX", "A2AService", "tool_id"]
