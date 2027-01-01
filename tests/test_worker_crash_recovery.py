"""Kill the worker process in the middle of a run, start a new one, and check what the run does (JAN-384).

These tests use real processes and a database file, because the point is what survives a process that is gone
without any cleanup: the durable row, its lease, and the stored plan state.

What they pin down:

- A run whose worker died is not lost: once its lease has run out, the next worker takes it up and finishes it.
- While the lease still holds, nobody else touches the run.
- A step that was in progress when the worker died runs again from the start (at least once), so its side effect
  can happen twice. That is the documented limit of a retry.
- A run whose work was already stored as complete is finished without running the step again (no second side
  effect).
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from janus import database, models
from janus import trigger_definition_service as definitions

ROOT = Path(__file__).resolve().parents[1]
LEASE_SECONDS = 60


@pytest.fixture
def crash_db(tmp_path):
    """A database file with one owner and one queued run of an automation; yields (session factory, paths, run id)."""
    database_file = tmp_path / "crash.db"
    engine = create_engine(f"sqlite:///{database_file}", connect_args={"check_same_thread": False})
    database.Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=True)
    with session_factory() as db:
        user = models.User(username="crash-owner", hashed_password="x", is_admin=False)
        db.add(user)
        db.commit()
        automation = definitions.create_definition(
            db, user.id, origin="user", name="Chore", objective="Do the chore.", tool_ids=["core"], kind="manual"
        )
        run = definitions.run_definition_now(db, automation)
        run_id = run.id
    yield session_factory, database_file, tmp_path / "effects.log", run_id
    engine.dispose()


def _start(database_file: Path, effects: Path, mode: str) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [sys.executable, str(ROOT / "tests" / "crashing_worker.py"), str(database_file), str(effects), mode],
        cwd=ROOT,
        env={
            **os.environ,
            "CRASH_TEST_LEASE_SECONDS": str(LEASE_SECONDS),
            "JANUS_RUNTIME_TRIGGER_WORKER_ENABLED": "false",
        },
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _run_to_end(database_file: Path, effects: Path, mode: str = "finish") -> str:
    process = _start(database_file, effects, mode)
    out, err = process.communicate(timeout=60)
    assert process.returncode in (0, 137), err
    return out


def _wait_for(condition, what: str, seconds: float = 30.0) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.05)
    raise AssertionError(f"timed out waiting for {what}")


def _run(session_factory, run_id: int) -> models.RuntimeTrigger:
    with session_factory() as db:
        record = db.get(models.RuntimeTrigger, run_id)
        db.expunge(record)
        return record


def _let_the_lease_run_out(session_factory, run_id: int) -> None:
    """Move the dead worker's claim into the past instead of waiting a minute for real."""
    with session_factory() as db:
        record = db.get(models.RuntimeTrigger, run_id)
        record.claimed_at = record.claimed_at - timedelta(seconds=LEASE_SECONDS + 1)
        db.commit()


def _effects(path: Path) -> list[str]:
    return path.read_text().splitlines() if path.exists() else []


def test_a_run_whose_worker_is_killed_mid_step_is_taken_up_again_and_finishes(crash_db):
    """Killed while the step runs: the row stays ``running`` under its lease, then the next worker finishes it."""
    session_factory, database_file, effects, run_id = crash_db
    worker = _start(database_file, effects, "hang")
    try:
        _wait_for(lambda: len(_effects(effects)) == 1, "the step to start")
        assert _run(session_factory, run_id).status == "running"
    finally:
        worker.send_signal(signal.SIGKILL)
        worker.wait(timeout=10)

    # Nothing cleaned up: the row still says running, with the dead worker's claim.
    orphan = _run(session_factory, run_id)
    assert (orphan.status, orphan.attempt_count) == ("running", 1)
    assert orphan.claim_token

    # While the lease holds, a new worker leaves the run alone.
    assert "worked 0 run(s)" in _run_to_end(database_file, effects)
    assert _run(session_factory, run_id).status == "running"
    assert len(_effects(effects)) == 1

    # After the lease ran out, the new worker takes the run up and finishes it.
    _let_the_lease_run_out(session_factory, run_id)
    assert "worked 1 run(s)" in _run_to_end(database_file, effects)
    done = _run(session_factory, run_id)
    assert (done.status, done.attempt_count, done.last_error) == ("completed", 2, None)
    assert done.completed_at is not None

    # The interrupted step ran again from the start: its side effect happened twice (at least once, not exactly once).
    assert len(_effects(effects)) == 2
    # A finished run is never worked again.
    assert "worked 0 run(s)" in _run_to_end(database_file, effects)
    assert len(_effects(effects)) == 2
    with session_factory() as db:
        assert db.query(models.RuntimeTrigger).count() == 1


def test_a_run_killed_after_its_work_was_stored_finishes_without_repeating_the_work(crash_db):
    """Killed between storing the finished plan and marking the run done: the restart completes it, no second effect."""
    session_factory, database_file, effects, run_id = crash_db
    _run_to_end(database_file, effects, "die-before-done")

    orphan = _run(session_factory, run_id)
    assert orphan.status == "running"
    assert len(_effects(effects)) == 1

    _let_the_lease_run_out(session_factory, run_id)
    assert "worked 1 run(s)" in _run_to_end(database_file, effects)

    done = _run(session_factory, run_id)
    assert (done.status, done.attempt_count) == ("completed", 2)
    assert len(_effects(effects)) == 1
