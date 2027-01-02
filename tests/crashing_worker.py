"""A real worker process for ``test_worker_crash_recovery.py``: it works on one run and is killed on the way.

Run as ``python tests/crashing_worker.py <database file> <effects file> <mode>``. The stand-in for the model writes
one line to the effects file for every time the run's step really executes, which is what "a side effect happened"
means in the test.

Modes:

- ``hang``: the step writes its line and then never returns; the parent kills the process while the run is
  ``running``.
- ``die-before-done``: the step returns and the plan state is stored as complete, then the process exits hard
  (no cleanup, like a kill) just before the run would be marked completed.
- ``finish``: works normally. The restarted worker.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path


def main(database_file: str, effects_file: str, mode: str) -> None:
    """Work the queue of ``database_file`` once, in the given mode."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from janus import trigger_service
    from janus.agent_task_runner import AgentTaskRun
    from janus.trigger_runtime import build_runtime_trigger_handler

    engine = create_engine(f"sqlite:///{database_file}", connect_args={"check_same_thread": False})
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=True)
    effects = Path(effects_file)

    def model(_db, _system_prompt, _tools, _objective) -> AgentTaskRun:
        with effects.open("a") as handle:
            handle.write(f"step ran in process {os.getpid()}\n")
        if mode == "hang":
            time.sleep(600)
        return AgentTaskRun(output="Done.", tool_calls=())

    if mode == "die-before-done":
        # The plan state is stored by the time the worker records success: stop hard right there.
        trigger_service._record_success = lambda *_args, **_kwargs: os._exit(137)  # type: ignore[assignment]

    worker = trigger_service.DurableTriggerWorker(
        session_factory,
        build_runtime_trigger_handler(session_factory, task_executor=model),
        lease_seconds=int(os.environ.get("CRASH_TEST_LEASE_SECONDS", "300")),
    )
    results = worker.run_once()
    print(f"worked {len(results)} run(s)", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
