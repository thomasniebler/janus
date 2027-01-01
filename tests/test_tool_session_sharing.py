"""Tools of one reply share its database session and run on several worker threads."""

import asyncio
import threading
import time

import pytest
from langchain_core.tools import tool
from sqlalchemy import text

from janus import database, models
from janus.agent_toolboxes.shared import ToolContext
from janus.runtime_adapter import RuntimeAdapter
from janus.tool_registry import ToolRegistry, ToolRegistryEntry


@pytest.fixture
def session(tmp_path):
    """A session on a real SQLite file, as the chat has one."""
    engine = database.create_app_engine(f"sqlite:///{tmp_path / 'shared.db'}")
    database.Base.metadata.create_all(engine)
    with database.Session(engine, expire_on_commit=False) as db:
        db.add(models.User(username="owner", hashed_password="x", is_admin=True))
        db.commit()
        yield db
    engine.dispose()


class _Overlap:
    """Counts how many threads are inside at once."""

    def __init__(self) -> None:
        self.most = self._inside = 0
        self._lock = threading.Lock()

    def __enter__(self) -> None:
        with self._lock:
            self._inside += 1
            self.most = max(self.most, self._inside)

    def __exit__(self, *_exc) -> None:
        with self._lock:
            self._inside -= 1


def _offered(db, build):
    entry = ToolRegistryEntry(
        id="probe",
        display_name="Probe",
        description="Reads the database.",
        required_capabilities=(),
        operation="read",
        risk_level="low",
        confirmation="never",
        docs_ref="tools.md#probe",
        builder=lambda context: build(context.tool_context),
    )
    user = db.query(models.User).one()
    prepared = RuntimeAdapter(db, user, registry=ToolRegistry([entry])).prepare_step(
        task_id="chat-1",
        objective="Look",
        requested_tool_ids=("probe",),
        task_mode="chat",
        allowed_tool_ids=frozenset({"probe"}),
        guard_tool_errors=True,
    )
    return next(offered for offered in prepared.tools if offered.name == "probe")


def _call_together(offered, times: int) -> list:
    """Call the tool like LangChain's AgentExecutor does for several calls of one model answer."""

    async def run():
        return await asyncio.gather(*(offered.ainvoke({}) for _ in range(times)))

    return asyncio.run(run())


def test_tools_called_at_once_use_the_session_one_at_a_time(session):
    """Two threads reading through one SQLite connection killed the server with SIGSEGV."""
    overlap = _Overlap()

    def build(context: ToolContext):
        @tool("probe")
        def probe() -> str:
            """Reads."""
            with overlap:
                time.sleep(0.02)
                return context.db.query(models.User).one().username

        return [probe]

    answers = _call_together(_offered(session, build), 5)

    assert answers == ["owner"] * 5
    assert overlap.most == 1


def test_a_tool_that_waits_for_the_web_lets_the_others_go_on(session):
    """Each call only gets through the barrier when the other one is waiting there too."""
    together = threading.Barrier(2, timeout=10)

    def build(context: ToolContext):
        @tool("probe")
        def probe() -> str:
            """Waits."""
            with database.released_session(context.db):
                together.wait()
            return str(context.db.execute(text("SELECT 1")).scalar())

        return [probe]

    assert _call_together(_offered(session, build), 2) == ["1", "1"]


def test_releasing_a_session_nobody_holds_does_nothing(session):
    """A tool called outside a reply, such as from a test or a script, has no lock to give back."""
    with database.released_session(session):
        pass
    with database.exclusive_session(session):
        assert session.execute(text("SELECT 1")).scalar() == 1
