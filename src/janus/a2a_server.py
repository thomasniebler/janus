"""The server side of the Agent2Agent (A2A) protocol: this instance's agent card and JSON-RPC methods.

A paired peer (see :mod:`janus.services.a2a_peer_service`) may ask one text question
(``SendMessage``, or ``message/send`` of the 0.x revision) and poll its task
(``GetTask`` / ``tasks/get``). Both protocol revisions are answered, chosen by the
method name the peer used. Every question starts a read-only task and returns at once
with its id, so no HTTP request outlives its proxy timeout; streaming, push
notifications, files and cancellation are not offered. What the peer sees comes from
:func:`janus.services.a2a_peer_questions.peer_view`: the tiers its ``auto_tier`` allows, and
anything above them only after the owner approved it; drafts, the audit header Janus keeps
on its own records (model, tool ids) and internal errors never leave the instance.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from janus import a2a_peer_runtime, config, models
from janus.services import a2a_client
from janus.services import a2a_peer_questions as peer_questions
from janus.services import a2a_peer_service as peers

CARD_VERSION = "1.0"
_SEND = {"SendMessage": True, "message/send": False}
_GET = {"GetTask": True, "tasks/get": False}
_CANCEL = {"CancelTask", "tasks/cancel"}

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
TASK_NOT_FOUND = -32001
UNSUPPORTED_OPERATION = -32004

#: Status metadata key a Janus asker reads to stop polling a task that waits for the answering owner.
AWAITING_APPROVAL_KEY = a2a_client.AWAITING_APPROVAL_KEY
#: What a peer is told when its question is refused: fixed texts, never an exception's own message.
REFUSALS = {
    "nothing_shared": "this peer is not allowed to read anything; the owner has to share tools with it",
    "busy": "too many tasks are in progress; try again shortly",
    "daily_limit": f"this peer asked {peers.MAX_QUESTIONS_PER_PEER_PER_DAY} questions in the last day; try again later",
}


class RpcError(Exception):
    """A JSON-RPC error to answer with."""

    def __init__(self, code: int, message: str):
        """Keep the JSON-RPC error code and the (fixed) message to answer with."""
        super().__init__(message)
        self.code = code
        self.message = message


def rpc_url() -> str:
    """The JSON-RPC endpoint this instance advertises, from its configured base URL."""
    return config.settings.base_url.rstrip("/") + "/api/a2a/rpc"


def agent_card() -> dict[str, Any]:
    """The agent card. Generic on purpose: nothing about the owner or what is shared with whom."""
    return {
        "name": "Janus",
        "description": (
            "A personal AI agent. It answers read-only questions from the data its owner chose to share with "
            "the asking peer, and does nothing else."
        ),
        "version": CARD_VERSION,
        "supportedInterfaces": [{"url": rpc_url(), "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}],
        "capabilities": {"streaming": False, "pushNotifications": False},
        "securitySchemes": {"bearer": {"type": "http", "scheme": "bearer"}},
        "security": [{"bearer": []}],
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain"],
        "skills": [
            {
                "id": "ask",
                "name": "Ask a question",
                "description": "Answers one self-contained question from the data shared with the asking peer.",
                "tags": ["personal-assistant", "read-only"],
            }
        ],
    }


def _text(part: Any) -> str | None:
    if isinstance(part, dict) and isinstance(part.get("text"), str):
        return part["text"]
    return None


def _question(params: Any) -> str:
    message = params.get("message") if isinstance(params, dict) else None
    parts = message.get("parts") if isinstance(message, dict) else None
    if not isinstance(parts, list) or not parts:
        raise RpcError(INVALID_PARAMS, "the message needs at least one text part")
    texts = [_text(part) for part in parts]
    if any(text is None for text in texts):
        raise RpcError(INVALID_PARAMS, "only text parts are supported")
    question = "\n".join(str(text) for text in texts).strip()
    if not question:
        raise RpcError(INVALID_PARAMS, "the message is empty")
    if len(question) > peers.MAX_QUESTION_CHARS:
        raise RpcError(INVALID_PARAMS, f"the message is longer than {peers.MAX_QUESTION_CHARS} characters")
    return question


def _task(question: models.A2APeerQuestion, *, v1: bool) -> dict[str, Any]:
    view = peer_questions.peer_view(question)
    state = "TASK_STATE_" + view.state.upper().replace("-", "_")
    task: dict[str, Any] = {
        "id": question.delegation_id,
        "contextId": question.delegation_id,
        "status": {"state": state if v1 else view.state},
    }
    if not v1:
        task["kind"] = "task"

    def part(text: str) -> dict[str, Any]:
        return {"text": text} if v1 else {"kind": "text", "text": text}

    if view.state == "completed":
        task["artifacts"] = [
            {"artifactId": f"{question.delegation_id}-answer", "name": "answer", "parts": [part(view.text)]}
        ]
    else:
        task["status"]["message"] = {
            "messageId": f"{question.delegation_id}-status",
            "role": "ROLE_AGENT" if v1 else "agent",
            "parts": [part(view.text)],
            **({} if v1 else {"kind": "message"}),
        }
    if view.awaiting_approval:
        # A Janus asker stops polling here and checks back later; other clients just see a working task.
        task["status"]["metadata"] = {AWAITING_APPROVAL_KEY: True}
    return task


def handle(db: Session, peer: models.A2APeer, request: Any) -> dict[str, Any]:
    """Answer one JSON-RPC request of an authenticated peer."""
    request_id = request.get("id") if isinstance(request, dict) else None
    try:
        if (
            not isinstance(request, dict)
            or request.get("jsonrpc") != "2.0"
            or not isinstance(request.get("method"), str)
        ):
            raise RpcError(INVALID_REQUEST, "not a JSON-RPC 2.0 request")
        method, params = request["method"], request.get("params")
        if method in _SEND:
            v1 = _SEND[method]
            try:
                record = a2a_peer_runtime.start_task(db, peer, _question(params))
                question = peers.get_question(db, peer, record.delegation_id)
            except peers.PeerError as exc:
                raise RpcError(UNSUPPORTED_OPERATION, REFUSALS.get(exc.reason, "the question was refused")) from exc
            if question is None:  # pragma: no cover - created in the same transaction as the task
                raise RpcError(TASK_NOT_FOUND, "task not found")
            result: dict[str, Any] = {"task": _task(question, v1=True)} if v1 else _task(question, v1=False)
        elif method in _GET:
            v1 = _GET[method]
            task_id = params.get("id") if isinstance(params, dict) else None
            if not isinstance(task_id, str) or not task_id:
                raise RpcError(INVALID_PARAMS, "id is required")
            found = peers.get_question(db, peer, task_id)
            if found is None:
                raise RpcError(TASK_NOT_FOUND, "task not found")
            result = _task(found, v1=v1)
        elif method in _CANCEL:
            raise RpcError(UNSUPPORTED_OPERATION, "tasks cannot be canceled")
        else:
            raise RpcError(METHOD_NOT_FOUND, "method not found")
    except RpcError as exc:
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": exc.code, "message": exc.message}}
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


__all__ = [
    "AWAITING_APPROVAL_KEY",
    "CARD_VERSION",
    "PARSE_ERROR",
    "REFUSALS",
    "RpcError",
    "agent_card",
    "handle",
    "rpc_url",
]
