"""``python -m evals.run``: run the scenarios against a model and write a report.

The model comes from ``--provider``/``--model`` or ``JANUS_EVAL_PROVIDER``/``JANUS_EVAL_MODEL``, its key from
``JANUS_EVAL_API_KEY`` (never from an argument, so it stays out of process lists and logs). ``--provider fake``
answers every message with one fixed sentence: it checks that the harness runs, not Janus.

Exit code: 0 when the pass rate reaches ``--min-pass-rate``, 1 when it does not, 2 when nothing could run.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from evals import harness
from evals.checks import Result
from evals.scenarios import SCENARIOS


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="evals", description=__doc__.split("\n\n")[0])
    parser.add_argument("--provider", default=os.environ.get("JANUS_EVAL_PROVIDER"))
    parser.add_argument("--model", default=os.environ.get("JANUS_EVAL_MODEL"))
    parser.add_argument("--utility-model", default=os.environ.get("JANUS_EVAL_UTILITY_MODEL"))
    parser.add_argument("--only", action="append", default=[], help="Run only scenarios whose name contains this.")
    parser.add_argument("--max-tokens", type=int, default=int(os.environ.get("JANUS_EVAL_MAX_TOKENS", "600000")))
    parser.add_argument("--min-pass-rate", type=float, default=0.0)
    parser.add_argument("--report", type=Path, default=Path("evals-report.json"))
    parser.add_argument("--list", action="store_true", help="List the scenarios and exit.")
    return parser.parse_args(argv)


def _use_fake_model() -> None:
    from janus import llm_service  # noqa: PLC0415 - after prepare_environment

    async def reply(self, *_args, **_kwargs):
        yield "This is the harness check speaking."

    async def title(self, _message):
        return "Harness check"

    llm_service.LLMService.__init__ = lambda self, **_kwargs: None  # type: ignore[method-assign]
    llm_service.LLMService.stream_agent_chat = reply  # type: ignore[method-assign]
    llm_service.LLMService.generate_conversation_title = title  # type: ignore[method-assign]


def main(argv: list[str] | None = None) -> int:
    """Run and report; see the module text for the exit codes."""
    args = _arguments(argv)
    scenarios = [s for s in SCENARIOS if not args.only or any(part in s.name for part in args.only)]
    if args.list:
        for scenario in scenarios:
            print(f"{scenario.name}: {scenario.about}")
        return 0
    if not args.provider or not args.model:
        print("Name a model: --provider and --model, or JANUS_EVAL_PROVIDER and JANUS_EVAL_MODEL.", file=sys.stderr)
        return 2
    model = harness.Model(args.provider, args.model, os.environ.get("JANUS_EVAL_API_KEY"), args.utility_model)

    _root, port = harness.prepare_environment()
    instance = harness.Instance(port)
    results: list[Result] = []
    skipped: list[str] = []
    try:
        if model.provider == "fake":
            _use_fake_model()
        else:
            instance.configure_model(model)
        for scenario in scenarios:
            if sum(result.tokens for result in results) >= args.max_tokens:
                skipped.append(scenario.name)
                continue
            result = harness.run_scenario(instance, scenario)
            results.append(result)
            mark = "pass" if result.passed else "FAIL"
            print(f"[{mark}] {result.name} ({result.tokens} tokens, {result.seconds}s)")
            for failure in result.failures:
                print(f"       {failure}")
    finally:
        instance.stop()

    summary = harness.report(model, results, skipped, args.max_tokens)
    args.report.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if not results:
        return 2
    print(f"{summary['passed']} of {summary['scenarios']} passed, {summary['tokens']} tokens, report: {args.report}")
    if skipped:
        print(f"{len(skipped)} not run: the token budget of {args.max_tokens} was used up.")
    return 0 if summary["pass_rate"] >= args.min_pass_rate else 1


if __name__ == "__main__":
    raise SystemExit(main())
