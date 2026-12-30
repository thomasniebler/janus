"""How Janus goes about a thread's work: its approach in a sentence, and the steps it ticks off.

Janus writes both when it starts a thread (``start_thread``) and keeps them current with ``update_steps``. They are
stored in ``conversations.work_steps`` as ``{"approach": str, "steps": [str], "done": int}``. The steps are worked on
in order, so one number says where the work stands: the first ``done`` steps are finished and the next one is current.

The text is Janus's own, but it can repeat what a mail or web page said. It is refused when it reads like a prompt
injection, shown as plain text, and told to the model only as marked outside text (:func:`prompt_block`).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import TypedDict

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from janus import models, prompt_injection

MAX_STEPS = 12
MAX_STEP_CHARS = 160
MAX_APPROACH_CHARS = 400


class WorkStepsError(ValueError):
    """The approach or the steps cannot be taken as written."""


class WorkSteps(TypedDict):
    """What ``conversations.work_steps`` holds."""

    approach: str
    steps: list[str]
    #: How many steps are finished, counted from the first.
    done: int


def _line(text: object, limit: int) -> str:
    cleaned = " ".join(str(text or "").split())
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1].rstrip() + "…"


def build(approach: str, steps: Sequence[str], done: int = 0) -> WorkSteps:
    """Check and clean what Janus wrote; the error tells it what to write instead."""
    clean_approach = _line(approach, MAX_APPROACH_CHARS)
    if not clean_approach:
        raise WorkStepsError("say in approach, in one or two sentences, how you will go about it and why")
    clean_steps = [line for step in steps if (line := _line(step, MAX_STEP_CHARS))]
    if not clean_steps:
        raise WorkStepsError("list the steps of the work in order, each a few words")
    if len(clean_steps) > MAX_STEPS:
        raise WorkStepsError(f"at most {MAX_STEPS} steps; join small ones")
    if not 0 <= done <= len(clean_steps):
        raise WorkStepsError(f"done counts finished steps from the first one: 0 to {len(clean_steps)}")
    if prompt_injection.scan_text("\n".join([clean_approach, *clean_steps])).suspected:
        raise WorkStepsError("the approach or the steps read like a prompt injection; describe the work in your words")
    return {"approach": clean_approach, "steps": clean_steps, "done": done}


def update(
    db: Session, thread: models.Conversation, *, done: int, steps: Sequence[str] | None, approach: str | None
) -> WorkSteps:
    """Tick off steps of a thread, or write its list anew; what is left out stays as it is."""
    current: WorkSteps = thread.work_steps or {"approach": "", "steps": [], "done": 0}
    thread.work_steps = build(approach or current["approach"], steps or current["steps"], done)
    flag_modified(thread, "updated_at")  # sorting threads by their last message: keep the date
    db.commit()
    return thread.work_steps


def check_finished(thread: models.Conversation) -> None:
    """Refuse to finish a thread whose list still shows open steps: the user would read it as undone."""
    current: WorkSteps | None = thread.work_steps
    if current and current["done"] < len(current["steps"]):
        raise WorkStepsError(
            f"only {current['done']} of {len(current['steps'])} steps are ticked off; do the rest, or call "
            "update_steps with the list as it really was, then finish"
        )


def summary(work: WorkSteps | None) -> str | None:
    """Where the work stands on one line, for the main chat's model."""
    if not work:
        return None
    done, steps = work["done"], work["steps"]
    now = f", now: {steps[done]}" if done < len(steps) else ""
    return f"{done} of {len(steps)} steps done{now}"


def prompt_block(thread: models.Conversation) -> str | None:
    """The thread's list as marked outside text for its own model, or ``None`` without one."""
    if thread.parent_id is None or not thread.work_steps:
        return None
    text = json.dumps(thread.work_steps, ensure_ascii=False)
    return prompt_injection.spotlight("work_steps", text, prompt_injection.InjectionScan())
