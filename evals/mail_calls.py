"""``python -m evals.mail_calls``: one call per mail against the four separate calls, on the labelled mail set.

Every mail is read both ways with the same model: ``separate`` asks for the priority, then for reminders,
topics and planner suggestions, each in its own call; ``one`` asks once (``MailAnalysis.read_email``). Bulk mail
that the signals file is not read at all by ``one``, and is still asked three times by ``separate``. The report
says, for each way, how many calls and tokens the set cost, how many mails got the right priority, how much of
what ``FOLLOWS`` expects was found, and how many quiet mails produced something anyway.

``--provider fake`` checks the runner without a model. Exit code: 0 when both ways ran, 2 when nothing could run.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from evals import harness
from evals.mail_set import CONTEXT, FOLLOWS, MAILS, ME, LabelledMail

SCHEMA = "janus.mail-call-evals/1"
WAYS = ("separate", "one")


class Spent:
    """Counts the model calls and tokens Janus records while one way reads the set."""

    def __init__(self) -> None:
        """Nothing spent yet."""
        self.calls = self.input_tokens = self.output_tokens = 0

    def record(self, _user: Any, _surface: str, _model: str, tokens: tuple[int, int] | None, _cached: int = 0) -> None:
        """Stands in for ``llm_usage.record``."""
        self.calls += 1
        self.input_tokens += (tokens or (0, 0))[0]
        self.output_tokens += (tokens or (0, 0))[1]


class FakeModel:
    """Answers nothing in particular: checks the runner, not Janus."""

    def __init__(self, spent: Spent) -> None:
        """Count into ``spent``."""
        self.spent = spent

    def _call(self) -> None:
        self.spent.record(None, "mail", "fake", (10, 5))

    def classify_email(self, _data: dict[str, Any], _context: Any = None) -> tuple[Any, ...]:
        """Digest, whatever the mail."""
        from janus import models  # noqa: PLC0415 - after prepare_environment

        self._call()
        return models.Priority.DIGEST, "Harness check", models.ConfidenceLevel.LOW

    def extract_email_reminders(self, _data: dict[str, Any], _context: Any = None) -> list[dict[str, Any]]:
        """No reminders."""
        self._call()
        return []

    extract_email_topics = extract_email_reminders

    def extract_planner_suggestions(self, _data: dict[str, Any], planner_context: Any = None) -> list[dict[str, Any]]:
        """No suggestions."""
        self._call()
        return []

    def read_email(self, _data: dict[str, Any], _context: Any = None, **_more: Any) -> dict[str, Any]:
        """The quiet default of a reading."""
        from janus.services import mail_reading  # noqa: PLC0415 - after prepare_environment

        self._call()
        return mail_reading.parse(None)


def found(outcome: dict[str, Any]) -> set[str]:
    """What one reading of a mail produced, in the words of ``FOLLOWS``."""
    produced = {"reminder"} if outcome["reminders"] else set()
    if outcome["suggestions"]:
        produced.add("task")
    if outcome["needs_reply"]:
        produced.add("reply")
    return produced


def score(outcomes: list[dict[str, Any]], spent: Spent, *, answers_reply: bool) -> dict[str, Any]:
    """Cost and quality of one way over the set."""
    asked = ("reminder", "task", "reply") if answers_reply else ("reminder", "task")
    expected = hits = noisy = 0
    for outcome in outcomes:
        wanted = set(FOLLOWS.get(outcome["name"], ())) & set(asked)
        produced = found(outcome) & set(asked)
        expected += len(wanted)
        hits += len(wanted & produced)
        noisy += bool(outcome["expected"] == "digest" and not FOLLOWS.get(outcome["name"]) and produced)
    return {
        "model_calls": spent.calls,
        "input_tokens": spent.input_tokens,
        "output_tokens": spent.output_tokens,
        "priority_correct": sum(o["got"] == o["expected"] for o in outcomes),
        "follows_expected": expected,
        "follows_found": hits,
        "quiet_mails_with_something": noisy,
        "topics_named": sum(len(o["topics"]) for o in outcomes),
        "results": outcomes,
    }


def read_mail(db: Any, account: Any, model: Any, labelled: LabelledMail, way: str) -> dict[str, Any]:
    """Read one labelled mail the given way."""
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
    known = signals.of(db, mail, account)
    data = mail.summary() | {"signals": known.lines()}
    outcome: dict[str, Any] = {"name": labelled.name, "expected": labelled.expected, "got": "digest"}
    outcome |= {"needs_reply": False, "reminders": [], "topics": [], "suggestions": []}
    bulk = bool(known.digest_reason)
    if way == "one":
        if not bulk:
            reading = model.read_email(data, {"planner": CONTEXT, "reminders": {}, "topics": {"active_topics": []}})
            outcome |= {key: reading[key] for key in ("needs_reply", "reminders", "topics", "suggestions")}
            outcome["got"] = "important" if reading["priority"] == models.Priority.IMPORTANT else "digest"
        return outcome
    if not bulk:
        priority, _reason, _confidence = model.classify_email(data, CONTEXT)
        outcome["got"] = "important" if priority == models.Priority.IMPORTANT else "digest"
    outcome["reminders"] = model.extract_email_reminders(data, {})
    outcome["topics"] = model.extract_email_topics(data, {"active_topics": []})
    outcome["suggestions"] = model.extract_planner_suggestions(data, planner_context=CONTEXT)
    return outcome


def markdown(report: dict[str, Any]) -> str:
    """The comparison as Markdown for a workflow summary; mail text is left out."""
    lines = [
        f"### One call per mail against four, model `{report['model']}`, {report['mails']} mails",
        "",
        "| Way | Model calls | Tokens in | Tokens out | Priority right | Follow-ups found | Noise on quiet mail |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for way in WAYS:
        part = report[way]
        lines.append(
            f"| {way} | {part['model_calls']} | {part['input_tokens']} | {part['output_tokens']} | "
            f"{part['priority_correct']} | {part['follows_found']} of {part['follows_expected']} | "
            f"{part['quiet_mails_with_something']} |"
        )
    lines += ["", "| Mail | Expected | separate | one |", "| --- | --- | --- | --- |"]
    pairs = zip(report["separate"]["results"], report["one"]["results"], strict=True)
    for separate, one in pairs:
        wanted = ", ".join(FOLLOWS.get(one["name"], ())) or "nothing"
        cells = [f"{o['got']}: {', '.join(sorted(found(o))) or 'nothing'}" for o in (separate, one)]
        lines.append(f"| {one['name']} | {one['expected']}: {wanted} | {cells[0]} | {cells[1]} |")
    return "\n".join(lines) + "\n"


def _model(provider: str, name: str, db: Any, spent: Spent) -> Any:
    if provider == "fake":
        return FakeModel(spent)
    from janus import llm_service, llm_usage  # noqa: PLC0415 - after prepare_environment

    llm_usage.record = spent.record  # type: ignore[assignment]  # count here instead of in the usage table
    override: dict[str, object] = {"llm_provider": provider, "model_override": name}
    if os.environ.get("JANUS_EVAL_API_KEY"):
        override[f"{provider}_api_key"] = os.environ["JANUS_EVAL_API_KEY"]
    return llm_service.LLMService(settings_override=override, db=db)


def run_ways(db: Any, provider: str, name: str) -> dict[str, Any]:
    """Read the whole set both ways for a fresh user with one mailbox."""
    from janus import models  # noqa: PLC0415 - after prepare_environment

    user = models.User(username="mail-call-eval", hashed_password="unused", is_admin=True)  # noqa: S106
    db.add(user)
    if db.query(models.Settings).first() is None:
        db.add(models.Settings())
    db.commit()
    account = models.EmailAccount(name="Eval", email=ME, password="unused", user_id=user.id)  # noqa: S106
    db.add(account)
    db.commit()
    report: dict[str, Any] = {}
    for way in WAYS:
        spent = Spent()
        model = _model(provider, name, db, spent)
        outcomes = [read_mail(db, account, model, labelled, way) for labelled in MAILS]
        report[way] = score(outcomes, spent, answers_reply=way == "one")
        print(f"{way}: {spent.calls} calls, {spent.input_tokens} + {spent.output_tokens} tokens")
    return report


def main(argv: list[str] | None = None) -> int:
    """Run and report; see the module text for the exit codes."""
    parser = argparse.ArgumentParser(prog="evals.mail_calls", description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--provider", default=os.environ.get("JANUS_EVAL_PROVIDER"))
    parser.add_argument("--model", default=os.environ.get("JANUS_EVAL_MODEL"))
    parser.add_argument("--report", type=Path, default=Path("mail-evals-calls.json"))
    parser.add_argument("--summary", action="store_true", help="Print the report at --report as Markdown and exit.")
    args = parser.parse_args(argv)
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
        ways = run_ways(db, args.provider, args.model)
    report = {"schema": SCHEMA, "model": f"{args.provider}/{args.model}", "mails": len(MAILS), **ways}
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    print(f"report: {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
