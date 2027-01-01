"""The transcript of an unattended run, kept while it works (services/run_transcript.py)."""

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from runtime_task_fixtures import add_delegation, add_trigger

from janus import config, llm_service, models, security
from janus.agent_task_runner import AgentTaskLimitError, run_agent_task
from janus.plan_graph import PlanStep, TaskContext
from janus.services import retention, run_transcript, user_deletion
from janus.services.agent_loop import ToolCallAction
from janus.services.run_transcript import TranscriptRecorder, entries_for_user
from janus.unattended_execution import execute_unattended_step_detailed, run_unattended_task


class _Scripted(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):  # noqa: D102 - the script ignores the tools
        return self


def _asks(name: str, text: str = "", **args) -> AIMessage:
    return AIMessage(content=text, tool_calls=[{"name": name, "args": args, "id": f"call-{name}"}])


def _user(db, username: str = "ann") -> models.User:
    user = models.User(username=username, hashed_password=security.security_service.get_password_hash("pw"))
    db.add(user)
    db.commit()
    return user


def _lines(db, user, task_id="task-1") -> list[tuple]:
    db.expire_all()
    return [
        (entry.kind, entry.text or entry.tool_name, entry.phase, entry.result_preview)
        for entry in entries_for_user(db, user.id, task_id)
    ]


def _recorder(db, user, task_id="task-1") -> TranscriptRecorder:
    return TranscriptRecorder(db, user.id, task_id, f"{task_id}::step-1")


def test_each_line_can_be_read_while_the_run_still_works(db):
    """The point of the transcript: notes and the running call are there before the run is over."""
    user = _user(db)
    seen: list[list[tuple]] = []

    @tool
    def look(query: str) -> str:
        """Look."""
        seen.append(_lines(db, user))
        return f"found {query}"

    model = _Scripted(
        responses=[_asks("look", "I look for the invoice first.", query="invoice"), AIMessage(content="It is paid.")]
    )
    run = run_agent_task(model, "system", [look], "Is it paid?", observer=_recorder(db, user))

    assert run.output == "It is paid."
    assert seen == [[("text", "I look for the invoice first.", None, None), ("tool", "look", "start", None)]]
    assert _lines(db, user) == [
        ("text", "I look for the invoice first.", None, None),
        ("tool", "look", "end", "found invoice"),
        ("text", "It is paid.", None, None),
    ]
    call = entries_for_user(db, user.id, "task-1")[1]
    assert call.args == {"query": "invoice"}
    assert call.duration_ms is not None


def test_a_failed_run_keeps_what_it_did_and_a_retry_is_a_new_attempt(db):
    """A tool that raises and a limit both end the run; the lines so far stay."""
    user = _user(db)

    @tool
    def look() -> str:
        """Look."""
        raise RuntimeError("mailbox is offline")

    @tool
    def wait() -> str:
        """Wait."""
        return "ERROR: wait failed: not now"

    with pytest.raises(RuntimeError, match="offline"):
        run_agent_task(_Scripted(responses=[_asks("look")]), "s", [look], "x", observer=_recorder(db, user))
    with pytest.raises(AgentTaskLimitError):
        model = _Scripted(responses=[_asks("wait")])
        run_agent_task(model, "s", [wait], "x", max_iterations=1, observer=_recorder(db, user))

    assert _lines(db, user) == [
        ("tool", "look", "error", "mailbox is offline"),
        ("tool", "wait", "error", "ERROR: wait failed: not now"),
    ]
    assert [entry.attempt for entry in entries_for_user(db, user.id, "task-1")] == [1, 2]


def test_an_unattended_step_writes_its_transcript_without_changing_its_result(db, monkeypatch):
    """The production executor records; the stored step result still names the tools only."""
    user = _user(db)
    model = _Scripted(responses=[_asks("get_current_time", "First the clock."), AIMessage(content="Noon.")])
    monkeypatch.setattr(llm_service, "build_llm_service", lambda *_a, **_k: SimpleNamespace(llm=model))
    task = TaskContext(task_id="run-7", objective="What time is it?", task_mode="trigger")
    step = PlanStep(step_id="run-7::step-1", objective=task.objective, required_tool_ids=("core",))

    outcome = execute_unattended_step_detailed(db, user, task, step, guidance="", task_executor=run_unattended_task)

    assert outcome.output == "Noon."
    assert "First the clock." not in outcome.result
    lines = _lines(db, user, "run-7")
    assert [line[:3] for line in lines] == [
        ("text", "First the clock.", None),
        ("tool", "get_current_time", "end"),
        ("text", "Noon.", None),
    ]


def test_arguments_are_redacted_and_long_texts_are_cut(db):
    """A transcript holds no credentials and stays small."""
    user = _user(db)
    recorder = _recorder(db, user)
    action = ToolCallAction("save", {"api_key": "sk-1", "note": "n"}, "c1")
    recorder.said("x" * (run_transcript.TEXT_MAX_CHARS + 10))
    recorder.tool_started(action)
    recorder.tool_finished(action, "y" * 10_000)

    text, call = entries_for_user(db, user.id, "task-1")
    assert len(text.text) == run_transcript.TEXT_MAX_CHARS
    assert call.args == {"api_key": "[redacted]", "note": "n"}
    assert call.result_truncated and len(call.result_preview) < 10_000


def test_an_endless_run_stops_writing_at_the_cap(db, monkeypatch):
    """An automation without a tool-call limit cannot fill the database."""
    user = _user(db)
    monkeypatch.setattr(run_transcript, "MAX_ENTRIES", 2)
    recorder = _recorder(db, user)
    for number in range(4):
        action = ToolCallAction("look", {}, f"c{number}")
        recorder.said(f"note {number}")
        recorder.tool_started(action)
        recorder.tool_finished(action, "ok")
    assert _lines(db, user) == [("text", "note 0", None, None), ("tool", "look", "end", "ok")]


def test_a_transcript_that_cannot_be_stored_never_stops_the_run(db, monkeypatch):
    """After the first failed write the recorder is quiet and the run answers."""
    user = _user(db)
    tries = []

    def broken(*_args, **_kwargs):
        tries.append(1)
        raise OSError("disk full")

    monkeypatch.setattr(TranscriptRecorder, "_add", broken)
    model = _Scripted(responses=[_asks("nothing", "A note."), AIMessage(content="Done.")])
    assert run_agent_task(model, "s", [], "x", observer=_recorder(db, user)).output == "Done."
    assert len(tries) == 1


def test_only_the_owner_reads_a_transcript(client, db):
    """Both kinds of run serve theirs; another user's run is a 404."""
    ann, bob = _user(db), _user(db, "bob")
    add_trigger(db, ann.id, "run-1", task_id="task-1", status="running")
    add_trigger(db, bob.id, "run-2", task_id="task-2")
    add_delegation(db, ann.id, "del-1", parent_task_id="task-1")
    add_delegation(db, bob.id, "del-2", parent_task_id="task-2")
    _recorder(db, ann).said("Ann's note")
    _recorder(db, ann, "child-del-1").said("Her background step")
    _recorder(db, bob, "task-1").said("Bob's note under the same task id")
    response = client.post("/api/auth/login", json={"username": "ann", "password": "pw"})
    assert response.status_code == 200

    body = client.get("/api/runtime/tasks/triggers/run-1/transcript").json()
    assert [(entry["kind"], entry["text"], entry["attempt"]) for entry in body["entries"]] == [
        ("text", "Ann's note", 1)
    ]
    body = client.get("/api/runtime/tasks/delegations/del-1/transcript").json()
    assert [entry["text"] for entry in body["entries"]] == ["Her background step"]
    assert client.get("/api/runtime/tasks/triggers/run-2/transcript").status_code == 404
    assert client.get("/api/runtime/tasks/delegations/del-2/transcript").status_code == 404


def test_transcripts_leave_with_age_and_with_their_user(db, monkeypatch):
    """They follow the limit of finished runs, and a deleted user takes theirs along."""
    ann, bob = _user(db), _user(db, "bob")
    _recorder(db, ann).said("old")
    _recorder(db, ann).said("new")
    _recorder(db, bob).said("bob's")
    now = datetime(2027, 1, 1, 12, 0)
    db.query(models.RunTranscriptEntry).update({"created_at": now})
    db.query(models.RunTranscriptEntry).filter_by(text="old").update({"created_at": now - timedelta(days=200)})
    db.commit()

    monkeypatch.setattr(config.settings, "retention_run_days", 0)
    retention.prune(db, now)
    assert len(_lines(db, ann)) == 2
    monkeypatch.setattr(config.settings, "retention_run_days", 180)
    retention.prune(db, now)
    assert [line[1] for line in _lines(db, ann)] == ["new"]

    user_deletion.delete_user(db, ann)
    assert [entry.text for entry in db.query(models.RunTranscriptEntry)] == ["bob's"]
