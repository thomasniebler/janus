"""A signed-in user with a scripted chat model, and helpers to talk in the main chat and its threads."""

import asyncio
import threading
import time

import pytest
from langchain_core.runnables.config import var_child_runnable_config

import janus.database as db_module
import janus.llm_service as llm_mod
from janus import models, security
from janus.services import chat_threads
from janus.services.tool_call_events import TOOL_EVENT_HANDLERS, ToolEventTracker
from janus.websocket.thread_runner import ThreadRunner

WAIT = 10
START = "(Start working on the task of this thread now.)"


class _Model:
    """A chat model that runs the scripted tool calls of a message, then answers; it can be held back."""

    def __init__(self):
        self.calls: dict[str, list[tuple[str, dict]]] = {}
        self.turns: list[dict] = []
        #: The files that came with each turn's message.
        self.attached: list[tuple] = []
        self.hold: threading.Event | None = None
        self.fail = False

    def seen(self, text: str) -> dict:
        """The turn whose prompt or message holds ``text``."""
        return next(turn for turn in self.turns if text in turn["system"] or text in turn["message"])


@pytest.fixture
def user(client, db):
    """The signed-in owner of the chats."""
    row = models.User(username="thread-user", hashed_password=security.security_service.get_password_hash("pw"))
    db.add(row)
    db.commit()
    response = client.post("/api/auth/login", json={"username": "thread-user", "password": "pw"})
    client.headers[security.CSRF_HEADER_NAME] = response.json()["csrf_token"]
    return row


@pytest.fixture
def model(monkeypatch, testing_session_local, client, user):
    """The scripted chat model.

    Threads run on the test server's loop: an earlier test may have started the app on a loop that is closed by now.
    """
    script = _Model()
    monkeypatch.setattr(chat_threads, "runner", ThreadRunner(client.server_loop()))
    monkeypatch.setattr(db_module, "SessionLocal", testing_session_local)
    monkeypatch.setattr(llm_mod.LLMService, "__init__", lambda self, **_kw: None)

    async def stream(self, system_prompt, tools, history, user_msg, *, attachments=(), **_kwargs):
        script.attached.append(attachments)
        by_name = {tool.name: tool for tool in tools}
        script.turns.append(
            {
                "system": system_prompt,
                "message": user_msg,
                "tools": set(by_name),
                "history": list(history),
                "parent_run": var_child_runnable_config.get(),
            }
        )
        said = user_msg.rsplit("\n\n", 1)[-1]
        yield "On it. "
        while script.hold is not None and said == START and not script.hold.is_set():
            await asyncio.sleep(0.01)
        if script.fail:
            raise RuntimeError("model gone")
        tracker = ToolEventTracker()
        for name, args in script.calls.pop(said, []):
            async for event in by_name[name].astream_events(args, version="v2"):
                handler = TOOL_EVENT_HANDLERS.get(event.get("event"))
                frame = getattr(tracker, handler)(event) if handler else None
                if frame is not None:
                    yield frame
        yield f"**Done** with {said}"

    async def title(self, msg):
        return "Title"

    monkeypatch.setattr(llm_mod.LLMService, "stream_agent_chat", stream)
    monkeypatch.setattr(llm_mod.LLMService, "generate_conversation_title", title)
    yield script
    if script.hold is not None:
        script.hold.set()


def main_chat(client) -> int:
    """The id of the user's main chat."""
    return client.get("/api/conversations/main").json()["id"]


def threads(client) -> list[dict]:
    """The user's threads, oldest first."""
    rows = client.get("/api/conversations/").json()
    return sorted((row for row in rows if row["parent_id"]), key=lambda row: row["id"])


def open_chat(client, chat: int):
    """A browser's socket on a chat."""
    return client.websocket_connect(f"/ws/chat?tool_events=1&resume=1&conversation_id={chat}")


def until(ws, last: str) -> list[str]:
    """The frames up to the one that starts with ``last``, or an error."""
    frames = []
    while not frames or not frames[-1].startswith((last, "__ERROR__")):
        frames.append(ws.receive_text(timeout=WAIT))
    return frames


def say(client, chat: int, text: str) -> list[str]:
    """Say something in a chat and wait for the reply."""
    with open_chat(client, chat) as ws:
        ws.send_text(text)
        return until(ws, "__END__")


def wait_until(check) -> None:
    """Wait until something the app's threads do has happened."""
    deadline = time.monotonic() + WAIT
    while not check():
        assert time.monotonic() < deadline, "condition not reached"
        time.sleep(0.02)


def states(client) -> list[str]:
    """What each thread is doing, oldest first."""
    return [thread["state"] for thread in threads(client)]


def start(title: str, task: str, **more) -> tuple[str, dict]:
    """A scripted ``start_thread`` call."""
    work = {"approach": f"Look at {title} first", "steps": ["Look", "Compare", "Answer"]}
    return ("start_thread", {"title": title, "task": task, **work, **more})
