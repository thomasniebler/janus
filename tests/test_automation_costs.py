"""What a run and an automation cost, and the daily limits for unattended work."""

from __future__ import annotations

from datetime import timedelta

import pytest

from janus import llm_costs, llm_usage, models
from janus import trigger_definition_service as definitions
from janus.agent_task_runner import AgentTaskRun, AgentToolCall
from janus.config import settings
from janus.services import automation_budget
from janus.services.stats_service import StatsService
from janus.time_utils import utcnow
from janus.trigger_runtime import build_runtime_trigger_handler
from janus.trigger_service import DurableTriggerWorker

MODEL = "openai/test-model"


@pytest.fixture
def user(db) -> models.User:
    """An owner."""
    record = models.User(username="cost-owner", hashed_password="x", is_admin=False)
    db.add(record)
    db.commit()
    return record


@pytest.fixture
def prices(monkeypatch):
    """Two dollars per million input tokens, ten per million output tokens."""
    monkeypatch.setattr(settings, "llm_prices", {MODEL: [2.0, 10.0]})


@pytest.fixture(autouse=True)
def usage_in_the_test_database(monkeypatch, testing_session_local):
    """``llm_usage`` opens its own session; point it at the test database."""
    monkeypatch.setattr("janus.database.SessionLocal", testing_session_local)


class _Model:
    """Stands in for the agent loop: two model calls, then optionally a tool that changes something."""

    def __init__(self, *, tokens=(1000, 200), write: bool = False):
        self.tokens = tokens
        self.write = write
        self.runs = 0

    def __call__(self, db, system_prompt, tools, objective):
        from janus import event_logger

        self.runs += 1
        owner = event_logger.current_owner()
        llm_usage.record(owner, "trigger", MODEL, self.tokens)
        llm_usage.record(owner, "trigger", MODEL, self.tokens)
        calls: tuple[AgentToolCall, ...] = ()
        if self.write:
            by_name = {tool.name: tool for tool in tools}
            result = by_name["create_local_task"].invoke({"title": "Call the bank"})
            calls = (
                AgentToolCall(tool="get_current_datetime", result="now"),
                AgentToolCall(tool="create_local_task", result=str(result)),
            )
        return AgentTaskRun(output="Done.", tool_calls=calls)


def _automation(db, user, **values) -> models.TriggerDefinition:
    return definitions.create_definition(
        db,
        user.id,
        **{
            "origin": "user",
            "name": "Tidy tasks",
            "objective": "Tidy the task list.",
            "tool_ids": ["core", "planner.local.write"],
            "kind": "manual",
            **values,
        },
    )


def _scheduled_run(db, automation, key: str) -> models.RuntimeTrigger:
    """Queue a run the way the scheduler does (not by hand)."""
    from janus.trigger_service import enqueue_trigger

    envelope = definitions.build_definition_envelope(
        automation, occurrence_key=key, kind=definitions.TriggerKind.SCHEDULED, source="test"
    )
    record, _ = enqueue_trigger(db, envelope, definition_id=automation.id)
    return record


def _work(testing_session_local, model) -> None:
    DurableTriggerWorker(
        testing_session_local, build_runtime_trigger_handler(testing_session_local, task_executor=model)
    ).run_once()


def test_a_run_records_its_calls_tokens_model_and_writes(db, testing_session_local, user, prices):
    """The run row carries what the run used; the day row still counts the same calls."""
    automation = _automation(db, user)
    record = definitions.run_definition_now(db, automation)

    _work(testing_session_local, _Model(write=True))

    db.refresh(record)
    assert record.status == "completed"
    assert (record.llm_calls, record.input_tokens, record.output_tokens) == (2, 2000, 400)
    assert record.llm_model == MODEL
    assert record.write_calls == 1
    assert db.query(models.PlannerTask).count() == 1
    assert automation_budget.used_today(db, user.id) == 2400
    assert llm_costs.estimate(record.llm_model, record.input_tokens, record.output_tokens) == pytest.approx(0.008)


def test_a_run_that_only_reads_counts_no_write(db, testing_session_local, user):
    """Reading tools are not changes."""
    record = definitions.run_definition_now(db, _automation(db, user))
    _work(testing_session_local, _Model())
    db.refresh(record)
    assert (record.llm_calls, record.write_calls) == (2, 0)


def test_usage_outside_a_run_is_not_put_on_any_run(db, testing_session_local, user):
    """A chat call made while no run is bound changes no run row."""
    record = definitions.run_definition_now(db, _automation(db, user))
    llm_usage.record(user.id, "chat", MODEL, (500, 50))
    db.refresh(record)
    assert record.llm_calls == 0
    assert automation_budget.used_today(db, user.id) == 0  # chat is not unattended work


def test_without_a_price_there_is_no_estimate_rather_than_a_wrong_one(prices):
    """An unknown model makes the sum unknown; no tokens cost nothing."""
    assert llm_costs.estimate("ollama/local", 1000, 1000) is None
    assert llm_costs.estimate("ollama/local", 0, 0) == 0.0
    assert llm_costs.total([(MODEL, 1_000_000, 0), ("ollama/local", 5, 5)]) is None
    assert llm_costs.total([(MODEL, 1_000_000, 100_000)]) == pytest.approx(3.0)


def test_the_daily_limit_skips_further_runs_and_tells_the_user_once(db, testing_session_local, user):
    """The run that reaches the limit finishes; the next ones are skipped with one notice for the day."""
    automation = _automation(db, user)
    budget = automation_budget.get(db, user.id)
    budget.daily_tokens = 2000
    db.commit()
    model = _Model()

    first = _scheduled_run(db, automation, "one")
    _work(testing_session_local, model)
    second = _scheduled_run(db, automation, "two")
    _work(testing_session_local, model)
    third = _scheduled_run(db, automation, "three")
    _work(testing_session_local, model)

    for record in (first, second, third):
        db.refresh(record)
    assert first.status == "completed"
    assert model.runs == 1
    assert second.status == third.status == "exhausted"
    assert "daily limit of 2,000 tokens" in second.last_error
    assert (second.llm_calls, third.llm_calls) == (0, 0)
    notices = db.query(models.Conversation).filter(models.Conversation.title == automation_budget.NOTICE_TITLE).all()
    assert len(notices) == 1


def test_a_run_started_by_hand_and_a_trial_pass_the_limit(db, testing_session_local, user):
    """The limit is for work nobody asked for just now."""
    from janus import trial_runs

    automation = _automation(db, user)
    budget = automation_budget.get(db, user.id)
    budget.daily_tokens = 1
    db.commit()
    llm_usage.record(user.id, "trigger", MODEL, (10, 10))
    model = _Model()

    by_hand = definitions.run_definition_now(db, automation)
    _work(testing_session_local, model)
    trial = trial_runs.start(db, automation)
    _work(testing_session_local, model)

    db.refresh(by_hand)
    db.refresh(trial)
    assert (by_hand.status, trial.status) == ("completed", "completed")
    assert model.runs == 2


def test_the_limit_per_automation_leaves_other_automations_alone(db, testing_session_local, user):
    """One automation at its own limit does not stop another."""
    greedy = _automation(db, user, name="Greedy")
    modest = _automation(db, user, name="Modest")
    budget = automation_budget.get(db, user.id)
    budget.per_automation_daily_tokens = 2000
    db.commit()
    model = _Model()

    _scheduled_run(db, greedy, "one")
    _work(testing_session_local, model)
    again = _scheduled_run(db, greedy, "two")
    _work(testing_session_local, model)
    other = _scheduled_run(db, modest, "one")
    _work(testing_session_local, model)

    db.refresh(again)
    db.refresh(other)
    assert again.status == "exhausted" and "Greedy has used up its daily limit" in again.last_error
    assert other.status == "completed"


def test_a_run_caught_up_today_counts_today_although_it_was_due_yesterday(db, user):
    """A run made up after downtime carries the time it was due; its tokens were still used today."""
    automation = _automation(db, user)
    caught_up = _scheduled_run(db, automation, "late")
    caught_up.created_at = utcnow().replace(tzinfo=None) - timedelta(days=1, hours=2)
    caught_up.claimed_at = utcnow().replace(tzinfo=None)
    caught_up.input_tokens, caught_up.output_tokens = 700, 300
    finished_yesterday = _scheduled_run(db, automation, "old")
    finished_yesterday.created_at = finished_yesterday.claimed_at = utcnow().replace(tzinfo=None) - timedelta(days=1)
    finished_yesterday.input_tokens, finished_yesterday.output_tokens = 5000, 5000
    db.commit()

    assert automation_budget.used_by_automation(db, user.id, automation.id) == 1000


def test_yesterdays_usage_does_not_count_today(db, testing_session_local, user):
    """The limit is per UTC day."""
    automation = _automation(db, user)
    budget = automation_budget.get(db, user.id)
    budget.daily_tokens = 100
    db.commit()
    yesterday = utcnow().date() - timedelta(days=1)
    db.add(
        models.LlmUsageDay(
            user_id=user.id, day=yesterday, surface="trigger", model=MODEL, calls=1, input_tokens=900, output_tokens=900
        )
    )
    db.commit()

    record = _scheduled_run(db, automation, "one")
    _work(testing_session_local, _Model())

    db.refresh(record)
    assert record.status == "completed"


def test_usage_per_automation_sums_runs_and_leaves_trials_out(db, testing_session_local, user, prices):
    """The Automations page shows runs, tokens, cost and how many runs changed something."""
    from janus import trial_runs

    automation = _automation(db, user)
    definitions.run_definition_now(db, automation)
    _work(testing_session_local, _Model(write=True))
    _scheduled_run(db, automation, "two")
    _work(testing_session_local, _Model())
    trial_runs.start(db, automation)
    _work(testing_session_local, _Model())

    [usage] = automation_budget.usage_by_automation(db, user.id, 30)

    assert usage == {
        "definition_id": automation.id,
        "runs": 2,
        "llm_calls": 4,
        "input_tokens": 4000,
        "output_tokens": 800,
        "changed_runs": 1,
        "estimated_cost": pytest.approx(0.016),
    }


def _login(client, db, user) -> None:
    from janus import security

    user.hashed_password = security.security_service.get_password_hash("secret-pass")
    db.commit()
    login = client.post("/api/auth/login", json={"username": user.username, "password": "secret-pass"})
    client.headers[security.CSRF_HEADER_NAME] = login.json()["csrf_token"]


def test_the_api_sets_the_limits_and_reports_usage_and_cost(client, db, testing_session_local, user, prices):
    """Budget, usage per automation, and the run list with its cost."""
    _login(client, db, user)
    automation = _automation(db, user)
    definitions.run_definition_now(db, automation)
    _work(testing_session_local, _Model(write=True))

    assert client.get("/api/runtime/definitions/budget").json() == {
        "daily_tokens": 0,
        "per_automation_daily_tokens": 0,
        "used_today": 2400,
    }
    saved = client.put(
        "/api/runtime/definitions/budget", json={"daily_tokens": 50_000, "per_automation_daily_tokens": 10_000}
    )
    assert saved.status_code == 200 and saved.json()["daily_tokens"] == 50_000
    assert (
        client.put(
            "/api/runtime/definitions/budget", json={"daily_tokens": -1, "per_automation_daily_tokens": 0}
        ).status_code
        == 422
    )

    [usage] = client.get("/api/runtime/definitions/usage", params={"days": 7}).json()
    assert (usage["runs"], usage["changed_runs"], usage["estimated_cost"]) == (1, 1, pytest.approx(0.008))
    [run] = client.get(f"/api/runtime/definitions/{automation.id}/runs").json()
    assert (run["llm_calls"], run["input_tokens"], run["write_calls"]) == (2, 2000, 1)
    assert run["estimated_cost"] == pytest.approx(0.008)


def test_another_users_usage_and_limits_stay_apart(client, db, testing_session_local, user):
    """Usage and limits are the owner's own."""
    other = models.User(username="cost-other", hashed_password="x", is_admin=False)
    db.add(other)
    db.commit()
    definitions.run_definition_now(db, _automation(db, other, name="Theirs"))
    _work(testing_session_local, _Model())
    _login(client, db, user)

    assert client.get("/api/runtime/definitions/usage").json() == []
    assert client.get("/api/runtime/definitions/budget").json()["used_today"] == 0


def test_stats_show_the_cost_per_day_and_per_briefing(db, testing_session_local, user, prices):
    """The Stats page gets a cost per day, for the range, and the average of a morning briefing."""
    from janus.builtin_triggers import BUILTIN_BRIEFING

    briefing = _automation(db, user, origin="system", builtin_key=BUILTIN_BRIEFING, name="Morning briefing")
    today = utcnow().date()
    for key, tokens in (("a", (3000, 500)), ("b", (1000, 300))):
        run = _scheduled_run(db, briefing, key)
        run.llm_calls, run.input_tokens, run.output_tokens, run.llm_model = 1, *tokens, MODEL
    db.add(
        models.LlmUsageDay(
            user_id=user.id, day=today, surface="trigger", model=MODEL, calls=2, input_tokens=4000, output_tokens=800
        )
    )
    db.commit()

    usage = StatsService(db).summary(user.id, days=7)["llm"]

    assert usage["estimated_cost"] == pytest.approx(0.016)
    assert usage["per_day"][-1]["estimated_cost"] == pytest.approx(0.016)
    assert usage["briefing"] == {"runs": 2, "average_tokens": 2400, "average_cost": pytest.approx(0.008)}


def test_stats_give_no_cost_when_a_used_model_has_no_price(db, user):
    """Better no number than one that is too low."""
    db.add(
        models.LlmUsageDay(
            user_id=user.id, day=utcnow().date(), surface="chat", model="x/y", calls=1, input_tokens=9, output_tokens=9
        )
    )
    db.commit()
    usage = StatsService(db).summary(user.id, days=7)["llm"]
    assert usage["estimated_cost"] is None
    assert usage["briefing"] == {"runs": 0, "average_tokens": 0, "average_cost": None}


def test_deleting_a_user_removes_the_limits(db, user):
    """The budget row goes with its owner."""
    from janus.services.user_deletion import delete_user

    automation_budget.get(db, user.id)
    db.commit()
    delete_user(db, user)
    db.commit()
    assert db.query(models.AutomationBudget).count() == 0
