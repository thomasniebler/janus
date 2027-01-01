"""``python -m evals.memory``: ask the golden memory questions and report how often the right fact is found.

Every fact in ``evals.memory_set`` is stored for a fresh user, then each question goes through the search
Janus's memory tools use (``MemoryService.list_facts``). Without ``--embedding-model`` only the keyword
ranking runs, which needs no model and is what the test suite checks in CI. With it (and
``JANUS_EVAL_API_KEY``), facts and questions are embedded too, which is what paraphrased questions need.
``--substring`` takes the keyword ranking an installation without SQLite's FTS5 has, the hosted one included.

Exit code: 0 when the share of questions answered in the first ``TOP`` hits reaches ``--min-recall``,
1 when it does not, 2 when nothing could run.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from evals import harness
from evals.memory_set import FACTS, KINDS, QUESTIONS

SCHEMA = "janus.memory-evals/1"
TOP = 5


def score(outcomes: list[dict[str, Any]]) -> dict[str, Any]:
    """Recall in the first ``TOP`` hits and mean reciprocal rank, over all questions and per kind."""
    return {
        "questions": len(outcomes),
        "found": sum(o["rank"] is not None for o in outcomes),
        "recall": _recall(outcomes),
        "mrr": _mrr(outcomes),
        "kinds": {
            kind: {"questions": len(of_kind), "recall": _recall(of_kind), "mrr": _mrr(of_kind)}
            for kind in KINDS
            if (of_kind := [o for o in outcomes if o["kind"] == kind])
        },
    }


def _recall(outcomes: list[dict[str, Any]]) -> float | None:
    return round(sum(o["rank"] is not None for o in outcomes) / len(outcomes), 3) if outcomes else None


def _mrr(outcomes: list[dict[str, Any]]) -> float | None:
    return round(sum(1 / o["rank"] for o in outcomes if o["rank"]) / len(outcomes), 3) if outcomes else None


def markdown(report: dict[str, Any]) -> str:
    """The report as Markdown for a workflow summary."""
    lines = [
        f"### Memory retrieval: {report['found']} of {report['questions']} questions find their fact",
        "",
        f"Ranking `{report['ranking']}`, first {TOP} hits: recall {report['recall']}, mean reciprocal rank "
        f"{report['mrr']}.",
        "",
        "| Kind | Questions | Recall | Mean reciprocal rank |",
        "| --- | --- | --- | --- |",
    ]
    lines += [f"| {kind} | {k['questions']} | {k['recall']} | {k['mrr']} |" for kind, k in report["kinds"].items()]
    missed = [o for o in report["results"] if o["rank"] is None]
    if missed:
        lines += ["", "Not found:", ""]
        lines += [f"- {o['question']} ({o['kind']}; got {', '.join(o['got']) or 'nothing'})" for o in missed]
    return "\n".join(lines) + "\n"


def run_set(db: Any, *, substring: bool = False) -> list[dict[str, Any]]:
    """Store every fact for a fresh user and ask every question; ``substring`` leaves the FTS5 index out."""
    from janus import models  # noqa: PLC0415 - after prepare_environment
    from janus.services import vector_index  # noqa: PLC0415
    from janus.services.memory_service import MemoryService  # noqa: PLC0415

    if substring:
        vector_index.get_keyword_index = lambda _db: None  # type: ignore[assignment]

    user = models.User(username="memory-eval", hashed_password="unused", is_admin=True)  # noqa: S106
    db.add(user)
    if db.query(models.Settings).first() is None:
        db.add(models.Settings())
    db.commit()
    service = MemoryService(db)
    keys: dict[int, str] = {}
    for fact in FACTS:
        stored = service.create_fact(user_id=user.id, summary=fact.summary, detail=fact.detail, user_stated=True)
        keys[stored.id] = fact.key
    outcomes = []
    for question in QUESTIONS:
        hits = service.list_facts(user.id, query=question.text, limit=TOP, touch_accessed=False)
        got = [keys[hit.id] for hit in hits]
        rank = next((place for place, key in enumerate(got, start=1) if key in question.expected), None)
        outcomes.append({"question": question.text, "kind": question.kind, "rank": rank, "got": got})
        print(f"[{'ok  ' if rank else 'MISS'}] {question.kind}: {question.text} -> {', '.join(got) or 'nothing'}")
    return outcomes


def keyword_ranking(db: Any, *, substring: bool) -> str:
    """Which keyword ranking a run used: ``fts5`` or ``substring``."""
    from janus.services import vector_index  # noqa: PLC0415 - after prepare_environment

    return "substring" if substring or vector_index.get_keyword_index(db) is None else "fts5"


def _use_embeddings(db: Any, provider: str, model: str, api_key: str | None) -> None:
    from janus import models, security  # noqa: PLC0415 - after prepare_environment

    settings = db.query(models.Settings).first() or models.Settings()
    settings.embedding_provider, settings.embedding_model = provider, model
    if api_key and provider in ("openai", "gemini"):
        setattr(settings, f"{provider}_api_key", security.security_service.encrypt(api_key))
    db.add(settings)
    db.commit()


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="evals.memory", description=__doc__.split("\n\n")[0])
    parser.add_argument("--embedding-provider", default=os.environ.get("JANUS_EVAL_PROVIDER"))
    parser.add_argument("--embedding-model", default=None, help="Embed facts and questions too; off by default.")
    parser.add_argument("--substring", action="store_true", help="Keyword ranking without FTS5, as hosted.")
    parser.add_argument("--min-recall", type=float, default=0.0)
    parser.add_argument("--report", type=Path, default=Path("memory-evals-report.json"))
    parser.add_argument("--summary", action="store_true", help="Print the report at --report as Markdown and exit.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run and report; see the module text for the exit codes."""
    args = _arguments(argv)
    if args.summary:
        print(markdown(json.loads(args.report.read_text(encoding="utf-8"))), end="")
        return 0
    if args.embedding_model and not args.embedding_provider:
        print("Name the embedding provider: --embedding-provider or JANUS_EVAL_PROVIDER.", file=sys.stderr)
        return 2
    harness.prepare_environment()
    from janus import database  # noqa: PLC0415 - after prepare_environment

    database.ensure_schema_up_to_date()
    with database.SessionLocal() as db:
        if args.embedding_model:
            _use_embeddings(db, args.embedding_provider, args.embedding_model, os.environ.get("JANUS_EVAL_API_KEY"))
        ranking = keyword_ranking(db, substring=args.substring)
        outcomes = run_set(db, substring=args.substring)
    if args.embedding_model:
        ranking += f" + {args.embedding_provider}/{args.embedding_model}"
    report = {"schema": SCHEMA, "ranking": ranking, **score(outcomes), "results": outcomes}
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{report['found']} of {report['questions']} found, report: {args.report}")
    return 0 if (report["recall"] or 0) >= args.min_recall else 1


if __name__ == "__main__":
    raise SystemExit(main())
