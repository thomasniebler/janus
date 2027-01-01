"""``python -m evals.summary REPORT``: a report as Markdown, for a workflow's summary.

Replies are left out on purpose: a model's text does not belong on a public run page.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def markdown(report: dict[str, Any]) -> str:
    """Return the summary of a ``janus.evals/1`` report."""
    lines = [
        f"### Behaviour evals: {report['passed']} of {report['scenarios']} passed",
        "",
        f"Model `{report['model']}`, tools by `{report.get('tool_selection_mode', 'selector')}`, "
        f"{report['tokens']} of at most {report['max_tokens']} tokens.",
        "",
        "| Scenario | Result | Tokens | First word after | What failed |",
        "| --- | --- | --- | --- | --- |",
    ]
    for result in report["results"]:
        failed = "; ".join(result["failures"]).replace("|", "\\|")[:300]
        first = result.get("first_word_seconds")
        waited = f"{first} s" if first is not None else ""
        mark = "pass" if result["passed"] else "FAIL"
        lines.append(f"| {result['name']} | {mark} | {result['tokens']} | {waited} | {failed} |")
    if report["skipped_over_budget"]:
        lines += ["", f"Not run, the token budget was used up: {', '.join(report['skipped_over_budget'])}."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(markdown(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))), end="")
