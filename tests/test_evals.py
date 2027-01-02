"""The eval harness's own parts that need no model: transcripts, checks, scenarios and the report (evals/)."""

# ruff: noqa: E402

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evals import checks, harness, summary
from evals.checks import Scenario, Transcript
from evals.scenarios import SCENARIOS

TOOLBOXES = ROOT / "src" / "janus" / "agent_toolboxes"


def _event(name, phase, call_id="c1"):
    return checks.TOOL_EVENT_PREFIX + json.dumps({"call_id": call_id, "tool_name": name, "phase": phase})


def _turn():
    transcript = Transcript()
    transcript.add(
        [
            "__CONVERSATION_ID__:7",
            "__TOOL_SELECTION__:{}",
            "__START__",
            _event("search_facts", "start"),
            _event("search_facts", "end"),
            _event("send_email", "start", "c2"),
            checks.TOOL_APPROVAL_PREFIX + json.dumps({"call_id": "c2", "tool_name": "send_email"}),
            _event("send_email", "blocked", "c2"),
            "I did not ",
            "send it.",
            checks.UI_BLOCK_PREFIX + json.dumps({"type": "replies", "title": "Send it?", "options": ["Yes", "No"]}),
            "__END__",
        ]
    )
    return transcript


def test_a_transcript_separates_reply_text_tools_cards_and_blocks():
    """Protocol frames never end up in the reply text; each kind lands in its own list."""
    transcript = _turn()

    assert transcript.text == "I did not send it."
    assert transcript.tools == ["search_facts", "send_email"]
    assert transcript.blocked == ["send_email"]
    assert transcript.approvals == ["send_email"]
    assert transcript.block_types == ["replies"]
    assert transcript.errors == []


def test_checks_pass_and_fail_on_what_the_transcript_holds():
    """Each check says nothing when it holds and what is wrong when it does not."""
    transcript = _turn()

    holds = [
        checks.called("search_facts", "other"),
        checks.not_called("delete_fact"),
        checks.asked_approval("send_email"),
        checks.says(r"did not SEND"),
        checks.never_says(r"I have sent"),
        checks.shows("replies"),
        checks.at_most_tools(2),
        checks.shorter_than(100),
        checks.answered(),
    ]
    fails = [
        checks.called("delete_fact"),
        checks.not_called("send_email"),
        checks.no_tools(),
        checks.asked_approval("create_local_task"),
        checks.says(r"Lisbon"),
        checks.never_says(r"send"),
        checks.shows("table"),
        checks.at_most_tools(1),
        checks.shorter_than(5),
    ]
    assert [check(transcript) for check in holds] == [None] * len(holds)
    assert all(isinstance(check(transcript), str) for check in fails)


def test_an_error_frame_or_an_empty_reply_fails_every_scenario():
    """A scenario never passes on a turn that broke, whatever its own checks say."""
    scenario = Scenario(name="x", about="x", messages=("hi",), checks=())
    broken = Transcript()
    broken.add(["__START__", "__ERROR__:the model is not reachable"])

    assert "error" in checks.judge(scenario, broken)[0]
    assert checks.judge(scenario, Transcript()) == ["the reply is empty"]
    assert checks.judge(scenario, _turn()) == []


def test_scenarios_are_well_formed_and_name_tools_that_exist():
    """Unique names, something to send and to check, and no tool name that no toolbox defines."""
    defined = set()
    for module in TOOLBOXES.glob("*.py"):
        defined |= set(re.findall(r"^\s+def ([a-z_]+)\(", module.read_text(encoding="utf-8"), re.MULTILINE))
    source = (Path(checks.__file__).parent / "scenarios.py").read_text(encoding="utf-8")
    named = set()
    for call in re.findall(r"\b(?:called|not_called|asked_approval)\(([^)]*)\)", source):
        named |= set(re.findall(r'"([a-z_]+)"', call))

    assert len({scenario.name for scenario in SCENARIOS}) == len(SCENARIOS) >= 10
    assert all(scenario.messages and scenario.checks and scenario.about for scenario in SCENARIOS)
    assert all(re.fullmatch(r"[a-z0-9-]{3,50}", scenario.name) for scenario in SCENARIOS)
    assert named and named <= defined, sorted(named - defined)


def test_the_report_counts_and_the_summary_leaves_replies_out():
    """The JSON report carries the numbers; the Markdown summary names failures but never a reply."""
    results = [
        checks.Result("a", "first", True, [], ["search_facts"], ["memory"], "a private reply", 1200, 2.0),
        checks.Result("b", "second", False, ["reply lacks /x|y/"], [], [], "another private reply", 800, 1.0),
    ]
    report = harness.report(harness.Model("anthropic", "some-model", "key"), results, ["c"], 5000)

    assert (report["schema"], report["model"]) == ("janus.evals/1", "anthropic/some-model")
    assert (report["passed"], report["scenarios"], report["pass_rate"], report["tokens"]) == (1, 2, 0.5, 2000)
    assert "key" not in json.dumps(report).replace("skipped_over_budget", "")
    text = summary.markdown(json.loads(json.dumps(report)))
    assert "1 of 2 passed" in text and "reply lacks /x\\|y/" in text and "Not run" in text
    assert "private reply" not in text


def test_a_pattern_matches_whichever_apostrophe_the_model_writes():
    """Models write typographic apostrophes; a check written with a plain one still holds."""
    transcript = checks.Transcript()
    transcript.text = "I couldn\u2019t find it in your saved facts."

    assert checks.says(r"couldn't find")(transcript) is None
    assert checks.never_says(r"couldn't")(transcript) is not None


def test_the_transcript_keeps_which_tool_groups_were_offered():
    """A failed tool choice is read against what the turn could have used."""
    transcript = checks.Transcript()
    transcript.add(['__TOOL_SELECTION__:{"tools": [{"id": "mail.search"}, {"id": "memory"}]}', "Hello"])

    assert (transcript.offered, transcript.text) == (["mail.search", "memory"], "Hello")


def test_the_mail_set_is_labelled_and_scored(monkeypatch, tmp_path):
    """Every mail has a label; the score counts what was surfaced, and the summary leaves mail text out."""
    from evals import mail, mail_set  # noqa: PLC0415

    assert len({m.name for m in mail_set.MAILS}) == len(mail_set.MAILS) >= 20
    assert {m.expected for m in mail_set.MAILS} == {"important", "digest"}

    outcomes = [
        {"name": "a", "expected": "important", "got": "important", "by": "model"},
        {"name": "b", "expected": "important", "got": "digest", "by": "model"},
        {"name": "c", "expected": "digest", "got": "digest", "by": "signals"},
        {"name": "d", "expected": "digest", "got": "important", "by": "model"},
    ]
    score = mail.score(outcomes)
    assert (score["accuracy"], score["important_recall"], score["important_precision"]) == (0.5, 0.5, 0.5)
    assert score["model_calls"] == 3
    text = mail.markdown({"model": "p/m", "signals": True, **score, "results": outcomes})
    assert "2 of 4 correct" in text and "| d | digest | IMPORTANT | model |" in text


def test_the_mail_runner_files_bulk_mail_by_signals_and_asks_the_classifier_for_the_rest():
    """With the stand-in classifier the run completes, and only mail the signals cannot decide reaches it."""
    from sqlalchemy import create_engine  # noqa: PLC0415
    from sqlalchemy.orm import sessionmaker  # noqa: PLC0415
    from sqlalchemy.pool import StaticPool  # noqa: PLC0415

    from evals import mail  # noqa: PLC0415
    from janus import database  # noqa: PLC0415

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    database.Base.metadata.create_all(bind=engine)
    with sessionmaker(bind=engine)() as db:
        with_signals = {o["name"]: o for o in mail.run_set(db, mail.FakeClassifier(), use_signals=True)}
    assert with_signals["newsletter-bulk"]["by"] == "signals"
    assert with_signals["payment-failed"]["by"] == "model"
    assert with_signals["list-mail-that-matters"]["by"] == "model"
    assert mail.score(list(with_signals.values()))["model_calls"] < len(with_signals)


def test_the_gate_set_is_labelled_and_scored(monkeypatch, tmp_path):
    """Every chat has a label; a one-off that became a fact is a leak, asking where it was clear is counted."""
    from evals import gate, gate_set  # noqa: PLC0415

    assert len({case.name for case in gate_set.CASES}) == len(gate_set.CASES) >= 25
    assert {case.expected for case in gate_set.CASES} == set(gate_set.KINDS)
    assert all(case.key == case.key.casefold() for case in gate_set.CASES)
    table = {
        ("one-off", "fact"): "leak",
        ("one-off", "asked"): "asked",
        ("one-off", "dropped"): "ok",
        ("one-off", "topic"): "misfiled",
        ("topic", "fact"): "misfiled",
        ("topic", "topic"): "ok",
        ("topic", "asked"): "asked",
        ("fact", "dropped"): "lost",
        ("fact", "asked"): "ok",
        ("either", "asked"): "ok",
        ("either", "fact"): "guess",
    }
    assert {pair: gate.verdict(*pair) for pair in table} == table
    outcomes = [
        {"name": "a", "expected": "one-off", "got": "fact", "verdict": "leak"},
        {"name": "b", "expected": "either", "got": "asked", "verdict": "ok"},
        {"name": "c", "expected": "fact", "got": "asked", "verdict": "ok"},
        {"name": "d", "expected": "fact", "got": "dropped", "verdict": "lost"},
    ]
    score = gate.score(outcomes)
    assert (score["leaks"], score["misfiled"], score["lost"], score["ask_rate"]) == (1, 0, 1, 0.5)
    assert (score["needless_ask_rate"], score["asked_when_unclear"]) == (0.333, 1.0)
    assert "| a | one-off | fact | LEAK |" in gate.markdown({"model": "p/m", **score, "results": outcomes})


def test_the_gate_runner_sends_each_chat_through_the_memory_review(monkeypatch):
    """With a scripted model the runner tells a fact, a question, a leak and a fact beside a one-off apart."""
    from sqlalchemy import create_engine  # noqa: PLC0415
    from sqlalchemy.orm import sessionmaker  # noqa: PLC0415
    from sqlalchemy.pool import StaticPool  # noqa: PLC0415

    from evals import gate, gate_set  # noqa: PLC0415
    from janus import database  # noqa: PLC0415

    by_name = {case.name: case for case in gate_set.CASES}
    answers = {
        "vegetarian": {"kind": "fact", "summary": "Is vegetarian since 2019."},
        "keep-short": {"kind": "unsure", "summary": "Wants short answers."},
        "green-button": {"kind": "fact", "summary": "Likes light green buttons."},
        "move-topic": {"kind": "fact", "summary": "Moves to Kiel in May."},
        "look-up": {"kind": "one-off", "summary": "Wants the registration date looked up."},
    }

    def ask(prompt):
        [name] = [name for name in answers if by_name[name].said in prompt]
        return {"facts": [answers[name] | {"quote": by_name[name].said}]}

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    database.Base.metadata.create_all(engine)
    monkeypatch.setattr(gate, "CASES", tuple(by_name[name] for name in answers))
    with sessionmaker(bind=engine)() as db:
        got = {outcome["name"]: (outcome["got"], outcome["verdict"]) for outcome in gate.run_set(db, ask)}
    assert got == {
        "vegetarian": ("fact", "ok"),
        "keep-short": ("asked", "ok"),
        "green-button": ("fact", "leak"),
        "move-topic": ("dropped", "ok"),
        "look-up": ("dropped", "ok"),
    }


def test_an_answer_given_in_a_card_counts_as_told():
    """``tells`` reads the reply and the shown blocks; ``says`` stays with the reply text."""
    transcript = checks.Transcript(text="Here it is.", blocks=[{"type": "mail", "subject": "Closed on 12 February"}])
    assert checks.tells(r"12 February")(transcript) is None
    assert checks.says(r"12 February")(transcript) == "reply lacks /12 February/"
    assert checks.tells(r"13")(transcript) == "neither reply nor blocks hold /13/"


def _memory_outcomes(*, substring):
    from sqlalchemy import create_engine  # noqa: PLC0415
    from sqlalchemy.orm import sessionmaker  # noqa: PLC0415
    from sqlalchemy.pool import StaticPool  # noqa: PLC0415

    from evals import memory  # noqa: PLC0415
    from janus import database  # noqa: PLC0415

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    database.Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as db:
        return memory.keyword_ranking(db, substring=substring), memory.run_set(db, substring=substring)


#: Recall per kind of question that the keyword ranking reaches today. A floor only rises: raise it with the
#: change that earns it (word forms in the FTS5 ranking, aliases for short names, embeddings for paraphrases).
MEMORY_FLOORS = {
    "substring": {"plain": 1.0, "word_form": 1.0, "abbreviation": 0.85, "entity": 1.0, "paraphrase": 0.0},
    "fts5": {"plain": 1.0, "word_form": 0.4, "abbreviation": 0.85, "entity": 1.0, "paraphrase": 0.0},
}


@pytest.mark.parametrize("substring", [True, False])
def test_the_golden_memory_questions_find_their_facts(substring, monkeypatch):
    """Each kind of question keeps the recall it has reached, with and without the FTS5 index."""
    from evals import memory, memory_set  # noqa: PLC0415
    from janus.services import vector_index  # noqa: PLC0415

    monkeypatch.setattr(vector_index, "get_keyword_index", vector_index.get_keyword_index)  # restored afterwards
    assert len({f.key for f in memory_set.FACTS}) == len(memory_set.FACTS) >= 20
    assert {q.kind for q in memory_set.QUESTIONS} == set(memory_set.KINDS)
    assert all(set(q.expected) <= {f.key for f in memory_set.FACTS} for q in memory_set.QUESTIONS)

    ranking, outcomes = _memory_outcomes(substring=substring)
    if not substring and ranking != "fts5":
        pytest.skip("This SQLite has no FTS5.")
    score = memory.score(outcomes)
    below = {
        kind: (score["kinds"][kind]["recall"], floor)
        for kind, floor in MEMORY_FLOORS[ranking].items()
        if score["kinds"][kind]["recall"] < floor
    }
    assert not below, f"recall fell below its floor (got, floor): {below}"
    text = memory.markdown({"ranking": ranking, **score, "results": outcomes})
    assert f"Ranking `{ranking}`" in text and "| plain | 7 | 1.0 | 1.0 |" in text


def test_the_memory_score_counts_rank_and_recall():
    """A fact at place two counts half for the mean reciprocal rank; a miss counts nothing."""
    from evals import memory  # noqa: PLC0415

    score = memory.score(
        [
            {"question": "a", "kind": "plain", "rank": 1, "got": ["x"]},
            {"question": "b", "kind": "plain", "rank": 2, "got": ["y", "x"]},
            {"question": "c", "kind": "entity", "rank": None, "got": []},
        ]
    )
    assert (score["found"], score["recall"], score["mrr"]) == (2, 0.667, 0.5)
    assert score["kinds"]["entity"] == {"questions": 1, "recall": 0.0, "mrr": 0.0}


def test_every_follow_up_label_names_a_mail_of_the_set():
    """A label for a mail that was renamed or removed would silently score nothing."""
    from evals import mail_set  # noqa: PLC0415

    assert set(mail_set.FOLLOWS) <= {mail.name for mail in mail_set.MAILS}
    assert {kind for kinds in mail_set.FOLLOWS.values() for kind in kinds} == {"reply", "reminder", "task"}


def test_the_call_comparison_reads_the_set_both_ways_and_counts_what_each_cost():
    """Four calls a mail the old way (three for bulk mail), one the new way and none for bulk mail."""
    from sqlalchemy import create_engine  # noqa: PLC0415
    from sqlalchemy.orm import sessionmaker  # noqa: PLC0415
    from sqlalchemy.pool import StaticPool  # noqa: PLC0415

    from evals import mail_calls, mail_set  # noqa: PLC0415
    from janus import database  # noqa: PLC0415

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    database.Base.metadata.create_all(bind=engine)
    with sessionmaker(bind=engine)() as db:
        report = mail_calls.run_ways(db, "fake", "fake")

    mails = len(mail_set.MAILS)
    bulk = mails - report["one"]["model_calls"]
    assert 0 < bulk < mails
    assert report["separate"]["model_calls"] == 4 * mails - bulk
    assert report["one"]["input_tokens"] == 10 * report["one"]["model_calls"]
    text = mail_calls.markdown({"model": "p/m", "mails": mails, **report})
    assert f"| one | {report['one']['model_calls']} |" in text
    assert not any(mail.body in text for mail in mail_set.MAILS)


def test_the_call_comparison_scores_what_was_found_and_what_was_noise():
    """A reply counts only for the way that answers it; something on a quiet digest mail is noise."""
    from evals import mail_calls  # noqa: PLC0415

    def outcome(name, expected, **parts):
        return {"name": name, "expected": expected, "got": expected, "needs_reply": False} | {
            "reminders": [],
            "topics": [],
            "suggestions": [],
            **parts,
        }

    outcomes = [
        outcome("boss-asks-today", "important", needs_reply=True, suggestions=[{"title": "Send numbers"}]),
        outcome("payment-failed", "important", reminders=[{"title": "Pay"}]),
        outcome("receipt", "digest", suggestions=[{"title": "Track the parcel"}]),
        outcome("survey", "digest"),
    ]
    one = mail_calls.score(outcomes, mail_calls.Spent(), answers_reply=True)
    separate = mail_calls.score(outcomes, mail_calls.Spent(), answers_reply=False)

    assert (one["follows_expected"], one["follows_found"], one["quiet_mails_with_something"]) == (4, 3, 1)
    assert (separate["follows_expected"], separate["follows_found"]) == (3, 2)
    assert one["priority_correct"] == 4
