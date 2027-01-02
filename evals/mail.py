"""``python -m evals.mail``: classify the labelled mail set and report how well important mail is surfaced.

Each mail goes the way the synchronous mail path takes it: the model-free signals first, then, unless they
file it as bulk, the one reading of the mail, of which this run scores the priority (``evals.mail_calls``
scores what else the reading finds). ``--no-signals`` has the model read every mail, which is the baseline the
signals are measured against. The model is named like in ``evals.run``; ``--provider fake``
files everything as digest and checks that the runner works.

Exit code: 0 when the accuracy reaches ``--min-accuracy``, 1 when it does not, 2 when nothing could run.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from evals import harness
from evals.mail_set import CONTEXT, MAILS, ME, LabelledMail

SCHEMA = "janus.mail-evals/1"


def score(outcomes: list[dict[str, Any]]) -> dict[str, Any]:
    """Accuracy over all mails, and recall and precision of what was surfaced as important."""
    important = [o for o in outcomes if o["expected"] == "important"]
    surfaced = [o for o in outcomes if o["got"] == "important"]
    hits = [o for o in surfaced if o["expected"] == "important"]
    return {
        "mails": len(outcomes),
        "correct": sum(o["got"] == o["expected"] for o in outcomes),
        "accuracy": _ratio(sum(o["got"] == o["expected"] for o in outcomes), len(outcomes)),
        "important_recall": _ratio(len(hits), len(important)),
        "important_precision": _ratio(len(hits), len(surfaced)),
        "model_calls": sum(o["by"] == "model" for o in outcomes),
    }


def _ratio(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


def markdown(report: dict[str, Any]) -> str:
    """The report as Markdown for a workflow summary; mail text is left out."""
    lines = [
        f"### Mail classification: {report['correct']} of {report['mails']} correct",
        "",
        f"Model `{report['model']}`, signals {'on' if report['signals'] else 'off'}: "
        f"recall of important mail {report['important_recall']}, precision {report['important_precision']}, "
        f"{report['model_calls']} model calls.",
        "",
        "| Mail | Expected | Got | Decided by |",
        "| --- | --- | --- | --- |",
    ]
    lines += [
        f"| {o['name']} | {o['expected']} | {o['got'] if o['got'] == o['expected'] else o['got'].upper()} | {o['by']} |"
        for o in report["results"]
    ]
    return "\n".join(lines) + "\n"


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="evals.mail", description=__doc__.split("\n\n")[0])
    parser.add_argument("--provider", default=os.environ.get("JANUS_EVAL_PROVIDER"))
    parser.add_argument("--model", default=os.environ.get("JANUS_EVAL_MODEL"))
    parser.add_argument("--no-signals", action="store_true", help="Classifier alone on every mail: the baseline.")
    parser.add_argument("--min-accuracy", type=float, default=0.0)
    parser.add_argument("--report", type=Path, default=Path("mail-evals-report.json"))
    parser.add_argument("--summary", action="store_true", help="Print the report at --report as Markdown and exit.")
    return parser.parse_args(argv)


class FakeClassifier:
    """Files everything as digest: checks the runner, not Janus."""

    def read_email(self, _email_data: dict[str, Any], _context: dict[str, Any] | None = None) -> dict[str, Any]:
        """Digest, whatever the mail."""
        from janus.services import mail_reading  # noqa: PLC0415 - after prepare_environment

        return mail_reading.parse(None)


def _classifier(provider: str, model: str, db: Any) -> Any:
    if provider == "fake":
        return FakeClassifier()
    from janus import llm_service  # noqa: PLC0415 - after prepare_environment

    override: dict[str, object] = {"llm_provider": provider, "model_override": model}
    if os.environ.get("JANUS_EVAL_API_KEY"):
        override[f"{provider}_api_key"] = os.environ["JANUS_EVAL_API_KEY"]
    return llm_service.LLMService(settings_override=override, db=db)


def classify(db: Any, account: Any, classifier: Any, labelled: LabelledMail, *, use_signals: bool) -> dict[str, Any]:
    """File one labelled mail as the synchronous mail path would, and say who decided."""
    from janus import models  # noqa: PLC0415 - after prepare_environment
    from janus.mail import signals  # noqa: PLC0415
    from janus.mail.incoming_mail import IncomingMail  # noqa: PLC0415

    db.query(models.EmailRecord).delete()
    seen, important = labelled.earlier
    for index in range(seen):
        priority = models.Priority.IMPORTANT if index < important else models.Priority.DIGEST
        db.add(models.EmailRecord(account_id=account.id, sender=labelled.sender, subject="earlier", priority=priority))
    db.commit()
    mail = IncomingMail(
        account_id=account.id,
        sender=labelled.sender,
        subject=labelled.subject,
        body=labelled.body,
        message_id=f"<{labelled.name}@evals>",
        recipients=labelled.recipients,
        headers=labelled.headers,
    )
    found = signals.of(db, mail, account) if use_signals else None
    if found is not None and found.digest_reason:
        return {"name": labelled.name, "expected": labelled.expected, "got": "digest", "by": "signals"}
    data = mail.summary() | ({"signals": found.lines()} if found is not None else {})
    reading = classifier.read_email(data, {"planner": CONTEXT})
    got = "important" if reading["priority"] == models.Priority.IMPORTANT else "digest"
    return {"name": labelled.name, "expected": labelled.expected, "got": got, "by": "model"}


def run_set(db: Any, classifier: Any, *, use_signals: bool) -> list[dict[str, Any]]:
    """Classify every labelled mail for a fresh user with one mailbox."""
    from janus import models  # noqa: PLC0415 - after prepare_environment

    user = models.User(username="mail-eval", hashed_password="unused", is_admin=True)  # noqa: S106
    db.add(user)
    if db.query(models.Settings).first() is None:
        db.add(models.Settings())
    db.commit()
    account = models.EmailAccount(name="Eval", email=ME, password="unused", user_id=user.id)  # noqa: S106
    db.add(account)
    db.commit()
    outcomes = []
    for labelled in MAILS:
        outcome = classify(db, account, classifier, labelled, use_signals=use_signals)
        outcomes.append(outcome)
        mark = "ok  " if outcome["got"] == outcome["expected"] else "MISS"
        print(f"[{mark}] {outcome['name']}: expected {outcome['expected']}, got {outcome['got']} ({outcome['by']})")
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
        outcomes = run_set(db, _classifier(args.provider, args.model, db), use_signals=not args.no_signals)
    report = {
        "schema": SCHEMA,
        "model": f"{args.provider}/{args.model}",
        "signals": not args.no_signals,
        **score(outcomes),
        "results": outcomes,
    }
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{report['correct']} of {report['mails']} correct, report: {args.report}")
    return 0 if (report["accuracy"] or 0) >= args.min_accuracy else 1


if __name__ == "__main__":
    raise SystemExit(main())
