"""A trial run of an automation: reading tools run, every other tool records its call and changes nothing."""

from __future__ import annotations

import pytest

from janus import models, trial_runs
from janus import trigger_definition_service as definitions
from janus.agent_task_runner import AgentTaskRun
from janus.plan_state import load_plan_outcomes
from janus.trigger_runtime import build_runtime_trigger_handler
from janus.trigger_service import DurableTriggerWorker, enqueue_trigger
from janus.unattended_execution import DRY_RUN_HEADER


@pytest.fixture
def user(db) -> models.User:
    """An owner with a mailbox."""
    record = models.User(username="trial-owner", hashed_password="x", is_admin=False)
    db.add(record)
    db.commit()
    db.add(models.EmailAccount(name="Mail", email="owner@example.com", password="secret", user_id=record.id))
    db.commit()
    return record


@pytest.fixture
def sent(monkeypatch) -> list[dict]:
    """What really went out by mail."""
    out: list[dict] = []
    monkeypatch.setattr(
        "janus.services.email_sender.EmailSender.send", lambda self, **kwargs: out.append(kwargs) or {"sent": True}
    )
    return out


class _Model:
    """Stands in for the agent loop: reads the time, then sends a mail and adds a task, like a model would."""

    def __init__(self):
        self.answers: dict[str, object] = {}
        self.prompt = ""

    def __call__(self, db, system_prompt, tools, objective):
        self.prompt = system_prompt
        by_name = {tool.name: tool for tool in tools}
        self.answers["time"] = by_name["get_current_datetime"].invoke({})
        self.answers["mail"] = by_name["send_email"].invoke(
            {"to": ["boss@example.com"], "subject": "Status", "body": "All good."}
        )
        self.answers["task"] = by_name["create_local_task"].invoke({"title": "Call the bank"})
        return AgentTaskRun(output="Trial: I would have sent the status mail.", tool_calls=())


def _automation(db, user, **values) -> models.TriggerDefinition:
    return definitions.create_definition(
        db,
        user.id,
        **{
            "origin": "user",
            "name": "Status mail",
            "objective": "Send the status mail to boss@example.com and add a task.",
            "tool_ids": ["core", "mail.send", "planner.local.write"],
            "kind": "manual",
            **values,
        },
    )


def _work(testing_session_local, model) -> None:
    DurableTriggerWorker(
        testing_session_local, build_runtime_trigger_handler(testing_session_local, task_executor=model)
    ).run_once()


def _result(db, user, record) -> str:
    db.expire_all()
    return load_plan_outcomes(db, user.id, [record.task_id])[record.task_id].result


def test_a_trial_stores_no_outside_change_and_lists_every_skipped_write(db, testing_session_local, user, sent):
    """The mail is not sent and the task is not created; both calls are listed, reading tools ran."""
    automation = _automation(db, user)
    model = _Model()

    record = trial_runs.start(db, automation)
    assert (record.dry_run, record.source) == (True, "definition-trial")
    _work(testing_session_local, model)

    db.refresh(record)
    assert record.status == "completed"
    assert sent == []
    assert db.query(models.PlannerTask).count() == 0
    assert str(model.answers["mail"]).startswith("TRIAL RUN: send_email was not run")
    assert str(model.answers["task"]).startswith("TRIAL RUN: create_local_task was not run")
    assert not str(model.answers["time"]).startswith("TRIAL RUN")
    assert "This run is a trial" in model.prompt
    result = _result(db, user, record)
    assert f"{DRY_RUN_HEADER} 2 call(s) were recorded instead of run." in result
    assert 'Would have run: send_email {"body": "All good.", "subject": "Status", "to": ["boss@example.com"]}' in result
    assert (
        'Would have run: create_local_task {"status": "Todo", "title": "Call the bank", "urgency": "normal"}' in result
    )
    # A trial is not the automation's last run.
    db.refresh(automation)
    assert automation.last_run_at is None


def test_the_same_automation_run_for_real_does_act(db, testing_session_local, user, sent):
    """The trial changes nothing about a real run."""
    automation = _automation(db, user)
    model = _Model()

    record = definitions.run_definition_now(db, automation)
    _work(testing_session_local, model)

    db.refresh(record)
    assert (record.dry_run, record.status, record.last_error) == (False, "completed", None)
    assert len(sent) == 1
    assert db.query(models.PlannerTask).count() == 1
    assert DRY_RUN_HEADER not in _result(db, user, record)
    assert "This run is a trial" not in model.prompt


def test_a_payload_cannot_make_or_unmake_a_trial(db, testing_session_local, user, sent):
    """Only the run's own row says whether it is a trial; what a payload claims is ignored."""
    automation = _automation(db, user)
    envelope = definitions.build_definition_envelope(
        automation,
        occurrence_key="claims-real",
        kind=definitions.TriggerKind.MANUAL,
        source="test",
        extra_payload={"dry_run": False},
    )
    enqueue_trigger(db, envelope, definition_id=automation.id, dry_run=True)

    _work(testing_session_local, _Model())

    assert sent == []
    assert db.query(models.PlannerTask).count() == 0


def test_credentials_in_a_recorded_call_are_redacted_and_long_arguments_cut(db, testing_session_local, user, sent):
    """The list of skipped writes is stored: it carries no secrets and stays short."""
    from langchain_core.tools import tool

    from janus.guarded_tools import DRY_RUN_ARGS_MAX_CHARS, ToolCallLog, dry_run_stub

    @tool
    def post_form(url: str, api_key: str, body: str) -> str:
        """Post a form."""
        raise AssertionError("a trial never runs the tool")

    log = ToolCallLog()
    stub = dry_run_stub(post_form, "web.post", log)
    assert stub.invoke({"url": "x", "api_key": "sk-secret", "body": "b" * 2000}).startswith("TRIAL RUN")
    [record] = log.recorded()
    assert (record.tool_name, record.tool_id) == ("post_form", "web.post")
    assert "sk-secret" not in record.detail and "[redacted]" in record.detail
    assert len(record.detail) <= DRY_RUN_ARGS_MAX_CHARS


def test_a_built_in_cannot_be_tried(db, testing_session_local, user):
    """A built-in prepares and delivers around the model, so a trial of it would still act."""
    builtin = _automation(db, user, origin="system", builtin_key="builtin.test", name="Seeded")
    with pytest.raises(definitions.TriggerDefinitionError, match="built-in"):
        trial_runs.start(db, builtin)
    # Even a row that claims to be a trial of one never runs.
    envelope = definitions.build_definition_envelope(
        builtin, occurrence_key="forced", kind=definitions.TriggerKind.MANUAL, source="test"
    )
    record, _ = enqueue_trigger(db, envelope, definition_id=builtin.id, dry_run=True)
    model = _Model()
    _work(testing_session_local, model)
    db.refresh(record)
    assert record.status in {"failed", "exhausted"} and "can be tried" in record.last_error
    assert model.answers == {}


def test_the_api_starts_a_trial_and_marks_it_in_the_run_list(client, db, testing_session_local, user, sent):
    """``POST /run?dry_run=true`` queues a trial; the run list says which runs were trials."""
    from janus import security

    user.hashed_password = security.security_service.get_password_hash("secret-pass")
    db.commit()
    login = client.post("/api/auth/login", json={"username": user.username, "password": "secret-pass"})
    client.headers[security.CSRF_HEADER_NAME] = login.json()["csrf_token"]
    automation = _automation(db, user)

    started = client.post(f"/api/runtime/definitions/{automation.id}/run", params={"dry_run": "true"})
    assert started.status_code == 202 and started.json()["dry_run"] is True
    real = client.post(f"/api/runtime/definitions/{automation.id}/run")
    assert real.json()["dry_run"] is False

    runs = client.get(f"/api/runtime/definitions/{automation.id}/runs").json()
    assert sorted(run["dry_run"] for run in runs) == [False, True]
