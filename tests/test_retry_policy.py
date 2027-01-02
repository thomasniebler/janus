"""Which failed runs are tried again, when, what a run that was given up on says, and the retry by hand."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from janus import models, retry_policy, run_retry, trigger_service
from janus import trigger_definition_service as definitions
from janus.triggers import SkippedRunError, TerminalTriggerError, TriggerEnvelope, TriggerKind

NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)


class _HttpError(Exception):
    """An SDK error that carries the provider's HTTP status."""

    def __init__(self, status_code: int):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


class _Response:
    status_code = 401


class _ClientError(Exception):
    """An HTTP client error that carries the response."""

    response = _Response()


@pytest.fixture
def user(db) -> models.User:
    """An owner."""
    record = models.User(username="retry-owner", hashed_password="x", is_admin=False)
    db.add(record)
    db.commit()
    return record


def _trigger(key: str, owner_id: int | None = None) -> TriggerEnvelope:
    return TriggerEnvelope(
        trigger_id=f"trigger-{key}",
        idempotency_key=key,
        task_id=f"task-{key}",
        kind=TriggerKind.SCHEDULED,
        source="test",
        payload={"source": "test"},
        created_at=datetime(2025, 12, 31, tzinfo=UTC),
        owner_id=owner_id,
    )


@pytest.mark.parametrize(
    "error",
    [
        TerminalTriggerError("denied"),
        PermissionError("no"),
        _HttpError(400),
        _HttpError(401),
        _HttpError(403),
        _HttpError(404),
        _HttpError(422),
        _ClientError("unauthorized"),
    ],
)
def test_errors_a_retry_cannot_fix_are_permanent(error):
    """A refusal, a rejected request and rejected credentials fail the same way again."""
    assert retry_policy.is_permanent(error)


@pytest.mark.parametrize(
    "error",
    [
        TimeoutError("slow"),
        ConnectionError("reset"),
        _HttpError(408),
        _HttpError(429),
        _HttpError(500),
        _HttpError(503),
        RuntimeError("database is locked"),
        ValueError("the model answered with broken JSON"),
    ],
)
def test_everything_else_is_tried_again(error):
    """A timeout, a rate limit, a server error and any unknown error may pass on the next attempt."""
    assert not retry_policy.is_permanent(error)


def test_the_cause_of_an_error_decides_too():
    """A wrapper around a permanent error is permanent."""
    try:
        try:
            raise _HttpError(401)
        except _HttpError as inner:
            raise RuntimeError("the step failed") from inner
    except RuntimeError as wrapped:
        assert retry_policy.is_permanent(wrapped)


def test_the_delay_doubles_stays_in_its_band_and_is_capped():
    """Jitter spreads the wait over the upper half of the doubled delay."""
    assert retry_policy.retry_delay(0, 3) == 0
    assert retry_policy.retry_delay(30, 1, rng=lambda: 0.0) == 15
    assert retry_policy.retry_delay(30, 1, rng=lambda: 1.0) == 30
    assert retry_policy.retry_delay(30, 3, rng=lambda: 1.0) == 120
    assert retry_policy.retry_delay(30, 20, rng=lambda: 1.0) == retry_policy.MAX_DELAY_SECONDS
    waits = {retry_policy.retry_delay(30, 2) for _ in range(50)}
    assert all(30 <= wait <= 60 for wait in waits) and len(waits) > 1


def test_the_reason_names_why_a_run_is_not_tried_again():
    """Skipped, permanent and out of attempts read differently."""
    assert retry_policy.ended_reason(SkippedRunError("Skipped: limit"), 1) == retry_policy.REASON_SKIPPED
    assert retry_policy.ended_reason(_HttpError(401), 1) == retry_policy.REASON_PERMANENT
    assert retry_policy.ended_reason(TimeoutError(), 3) == "Gave up after 3 attempts."
    assert retry_policy.ended_reason(TimeoutError(), 1) == "Gave up after 1 attempt."


def test_the_worker_waits_with_jitter_and_records_why_it_gave_up(db, testing_session_local, monkeypatch):
    """A transient failure waits in its band; after the last attempt the row says that it gave up."""
    record, _ = trigger_service.enqueue_trigger(db, _trigger("flaky"))
    monkeypatch.setattr(retry_policy.random, "random", lambda: 0.5)

    def handler(_trigger):
        raise TimeoutError("the provider did not answer")

    worker = trigger_service.DurableTriggerWorker(
        testing_session_local, handler, max_attempts=2, retry_backoff_seconds=40
    )
    worker.run_once(now=NOW)
    db.refresh(record)
    assert (record.status, record.ended_reason) == ("failed", None)
    assert record.next_attempt_at == (NOW + timedelta(seconds=30)).replace(tzinfo=None)

    assert worker.run_once(now=NOW + timedelta(seconds=29)) == []
    worker.run_once(now=NOW + timedelta(seconds=31))
    db.refresh(record)
    assert (record.status, record.attempt_count) == ("exhausted", 2)
    assert record.ended_reason == "Gave up after 2 attempts."
    assert record.last_error == "the provider did not answer"


def test_the_worker_does_not_spend_attempts_on_rejected_credentials(db, testing_session_local):
    """A provider's 401 is given up on at once, with the reason."""
    record, _ = trigger_service.enqueue_trigger(db, _trigger("denied"))
    calls = []

    def handler(_trigger):
        calls.append(1)
        raise _HttpError(401)

    trigger_service.DurableTriggerWorker(testing_session_local, handler, max_attempts=3).run_once(now=NOW)
    trigger_service.DurableTriggerWorker(testing_session_local, handler, max_attempts=3).run_once(now=NOW)

    db.refresh(record)
    assert len(calls) == 1
    assert (record.status, record.attempt_count) == ("exhausted", 1)
    assert record.ended_reason == retry_policy.REASON_PERMANENT


def _exhausted(db, testing_session_local, key: str, owner_id: int, definition_id: int | None = None):
    record, _ = trigger_service.enqueue_trigger(db, _trigger(key, owner_id), definition_id=definition_id)

    def handler(_trigger):
        raise TimeoutError("no answer")

    trigger_service.DurableTriggerWorker(testing_session_local, handler, max_attempts=1).run_once(now=NOW)
    db.refresh(record)
    assert record.status == "exhausted"
    return record


def test_a_run_given_up_on_can_be_tried_again_by_hand(db, testing_session_local, user):
    """The same row is queued with a fresh attempt budget and then runs."""
    record = _exhausted(db, testing_session_local, "again", user.id)

    queued = run_retry.retry_run(db, user.id, record.trigger_id)

    assert queued is not None and queued.id == record.id
    assert (queued.status, queued.attempt_count, queued.last_error, queued.ended_reason) == ("queued", 0, None, None)
    assert queued.manual_retries == 1
    trigger_service.DurableTriggerWorker(testing_session_local, lambda _trigger: "done").run_once(now=NOW)
    db.refresh(record)
    assert (record.status, record.attempt_count) == ("completed", 1)


def test_only_an_exhausted_run_of_ones_own_can_be_tried_again(db, testing_session_local, user):
    """A queued run, another user's run and a run of a switched-off automation are refused."""
    other = models.User(username="retry-other", hashed_password="x", is_admin=False)
    db.add(other)
    db.commit()
    theirs = _exhausted(db, testing_session_local, "theirs", other.id)
    assert run_retry.retry_run(db, user.id, theirs.trigger_id) is None
    db.refresh(theirs)
    assert theirs.status == "exhausted"

    waiting, _ = trigger_service.enqueue_trigger(db, _trigger("waiting", user.id))
    with pytest.raises(run_retry.RetryRefusedError, match="given up on"):
        run_retry.retry_run(db, user.id, waiting.trigger_id)

    automation = definitions.create_definition(
        db, user.id, origin="user", name="Chore", objective="Do the chore.", tool_ids=["core"], kind="manual"
    )
    run = _exhausted(db, testing_session_local, "chore", user.id, automation.id)
    definitions.update_definition(db, automation, enabled=False)
    with pytest.raises(run_retry.RetryRefusedError, match="switched off"):
        run_retry.retry_run(db, user.id, run.trigger_id)


def test_the_api_tries_a_run_again_and_refuses_what_is_not_exhausted(client, db, testing_session_local, user):
    """``POST .../retry`` answers with the queued run, 409 for a run that is not exhausted, 404 for an unknown one."""
    from janus import security

    user.hashed_password = security.security_service.get_password_hash("secret-pass")
    db.commit()
    login = client.post("/api/auth/login", json={"username": user.username, "password": "secret-pass"})
    client.headers[security.CSRF_HEADER_NAME] = login.json()["csrf_token"]
    record = _exhausted(db, testing_session_local, "api", user.id)

    listed = client.get("/api/runtime/triggers/").json()["items"][0]
    assert listed["ended_reason"] == "Gave up after 1 attempt."

    answer = client.post(f"/api/runtime/tasks/triggers/{record.trigger_id}/retry")
    assert answer.status_code == 200
    assert (answer.json()["status"], answer.json()["manual_retries"]) == ("queued", 1)
    assert client.post(f"/api/runtime/tasks/triggers/{record.trigger_id}/retry").status_code == 409
    assert client.post("/api/runtime/tasks/triggers/unknown/retry").status_code == 404
