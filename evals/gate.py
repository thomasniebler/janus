"""``python -m evals.gate``: what the memory write gate does with the labelled chats of ``evals.gate_set``.

Each chat goes the way the nightly memory review takes it: the learning prompt, the model's labels, and the gate
that stores a fact, keeps a topic note, asks the owner, or drops the entry. The report counts the one-offs that
became facts (the gate's one hard failure), the facts that were lost, what was filed in the wrong place, and
the ask rate: how often Janus asked
instead of deciding. The model is named like in ``evals.run``; ``--provider fake`` drops everything and checks
that the runner works.

Exit code: 0 when at most ``--max-leaks`` one-offs became facts, 1 when more did, 2 when nothing could run.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

from evals import harness
from evals.gate_set import CASES, Said

SCHEMA = "janus.gate-evals/1"
#: What the gate did with an entry.
FACT, ASKED, TOPIC, DROPPED = "fact", "asked", "topic", "dropped"


def verdict(expected: str, got: str) -> str:
    """How the gate did: ``ok``, or what went wrong.

    ``leak``: a one-off became a fact. ``misfiled``: what belongs to one topic became a general fact, or a one-off a
    topic note. ``lost``: a fact was dropped. ``asked``: the owner is asked about what was clear. ``guess``: what
    could be either was decided without asking.
    """
    if expected == "either":
        return "ok" if got == ASKED else "guess"
    if expected == "fact":
        return "ok" if got in (FACT, ASKED) else "lost"
    if got == ASKED:
        return "asked"
    if expected == "topic":
        return "misfiled" if got == FACT else "ok"
    return {FACT: "leak", TOPIC: "misfiled"}.get(got, "ok")


def score(outcomes: list[dict[str, Any]]) -> dict[str, Any]:
    """Leaks, lost facts, and the ask rate over all chats and over those that are clearly one thing."""
    clear = [o for o in outcomes if o["expected"] != "either"]
    return {
        "chats": len(outcomes),
        "leaks": sum(o["verdict"] == "leak" for o in outcomes),
        "misfiled": sum(o["verdict"] == "misfiled" for o in outcomes),
        "lost": sum(o["verdict"] == "lost" for o in outcomes),
        "asked": sum(o["got"] == ASKED for o in outcomes),
        "ask_rate": _ratio(sum(o["got"] == ASKED for o in outcomes), len(outcomes)),
        "needless_ask_rate": _ratio(sum(o["got"] == ASKED for o in clear), len(clear)),
        "asked_when_unclear": _ratio(
            sum(o["got"] == ASKED for o in outcomes if o["expected"] == "either"), len(outcomes) - len(clear)
        ),
    }


def _ratio(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


def markdown(report: dict[str, Any]) -> str:
    """The report as Markdown for a workflow summary."""
    lines = [
        f"### Memory write gate: {report['leaks']} one-offs became facts, {report['lost']} facts were lost, "
        f"{report['misfiled']} entries were filed in the wrong place",
        "",
        f"Model `{report['model']}`, {report['chats']} chats: asked the owner in {report['asked']} "
        f"(ask rate {report['ask_rate']}; {report['needless_ask_rate']} where the entry was clear, "
        f"{report['asked_when_unclear']} where it was not).",
        "",
        "| Chat | Should be | Gate did | |",
        "| --- | --- | --- | --- |",
    ]
    lines += [
        f"| {o['name']} | {o['expected']} | {o['got']} | {'' if o['verdict'] == 'ok' else o['verdict'].upper()} |"
        for o in report["results"]
    ]
    return "\n".join(lines) + "\n"


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="evals.gate", description=__doc__.split("\n\n")[0])
    parser.add_argument("--provider", default=os.environ.get("JANUS_EVAL_PROVIDER"))
    parser.add_argument("--model", default=os.environ.get("JANUS_EVAL_MODEL"))
    parser.add_argument("--max-leaks", type=int, default=0)
    parser.add_argument("--report", type=Path, default=Path("gate-evals-report.json"))
    parser.add_argument("--summary", action="store_true", help="Print the report at --report as Markdown and exit.")
    return parser.parse_args(argv)


def _ask(provider: str, model: str, db: Any) -> Any:
    """The function that returns the model's JSON for a prompt."""
    if provider == "fake":
        return lambda _prompt: {"facts": []}
    from janus import llm_service  # noqa: PLC0415 - after prepare_environment
    from janus.services import knowledge_extraction, llm_messages  # noqa: PLC0415

    override: dict[str, object] = {"llm_provider": provider, "model_override": model}
    if os.environ.get("JANUS_EVAL_API_KEY"):
        override[f"{provider}_api_key"] = os.environ["JANUS_EVAL_API_KEY"]
    service = llm_service.LLMService(settings_override=override, db=db)
    return lambda prompt: knowledge_extraction.parse_output(llm_messages.message_text(service.llm.invoke(prompt)))


def judge(db: Any, user: Any, ask: Any, case: Said) -> dict[str, Any]:
    """Let the memory review learn from one chat and say what the gate did with the entry under test."""
    from janus import models  # noqa: PLC0415 - after prepare_environment
    from janus.services import memory_learning  # noqa: PLC0415
    from janus.time_utils import utcnow  # noqa: PLC0415

    kept = (models.AgentMemoryFact, models.TopicNote, models.ConversationMessage, models.Conversation)
    for table in (*kept, models.TrackedTopic):
        db.query(table).delete()
    then = utcnow().replace(tzinfo=None) - timedelta(hours=2)
    chat = models.Conversation(user_id=user.id, title="Chat", created_at=then, updated_at=then)
    db.add(chat)
    db.flush()
    for role, text in ((models.MessageRole.USER, case.said), (models.MessageRole.ASSISTANT, case.reply)):
        db.add(models.ConversationMessage(conversation_id=chat.id, role=role, content=text, created_at=then))
    db.commit()
    memory_learning.learn(db, user.id, utcnow().replace(tzinfo=None), lambda _prompt: True, ask)

    def about(text: str) -> bool:
        lowered = text.casefold()
        return case.key in lowered or not (case.beside and case.beside in lowered)

    rows = [row for row in db.query(models.AgentMemoryFact).all() if about(f"{row.summary} {row.detail or ''}")]
    if any(row.status == models.AgentMemoryStatus.ACTIVE for row in rows):
        got = FACT
    elif rows:
        got = ASKED
    else:
        got = TOPIC if any(about(note.text) for note in db.query(models.TopicNote).all()) else DROPPED
    return {"name": case.name, "expected": case.expected, "got": got, "verdict": verdict(case.expected, got)}


def run_set(db: Any, ask: Any) -> list[dict[str, Any]]:
    """Judge every labelled chat for a fresh user."""
    from janus import models  # noqa: PLC0415 - after prepare_environment

    user = models.User(username="gate-eval", hashed_password="unused", is_admin=True)  # noqa: S106
    db.add(user)
    if db.query(models.Settings).first() is None:
        db.add(models.Settings())
    db.commit()
    outcomes = []
    for case in CASES:
        outcome = judge(db, user, ask, case)
        outcomes.append(outcome)
        print(f"[{outcome['verdict']:5}] {case.name}: should be {case.expected}, gate did: {outcome['got']}")
    return outcomes


def main(argv: list[str] | None = None) -> int:
    """Run and report; see the module text for the exit codes."""
    args = _arguments(argv)
    if args.summary:
        print(markdown(json.loads(args.report.read_text(encoding="utf-8"))), end="")
        return 0
    if not args.provider or not args.model:
        print("Name a model: --provider and --model, or JANUS_EVAL_PROVIDER and JANUS_EVAL_MODEL.", file=sys.stderr)
        return 2
    harness.prepare_environment()
    from janus import database  # noqa: PLC0415 - after prepare_environment

    database.ensure_schema_up_to_date()
    with database.SessionLocal() as db:
        outcomes = run_set(db, _ask(args.provider, args.model, db))
    report = {"schema": SCHEMA, "model": f"{args.provider}/{args.model}", **score(outcomes), "results": outcomes}
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"{report['leaks']} leaks, {report['misfiled']} misfiled, {report['lost']} lost, "
        f"ask rate {report['ask_rate']}, report: {args.report}"
    )
    return 0 if report["leaks"] <= args.max_leaks else 1


if __name__ == "__main__":
    raise SystemExit(main())
