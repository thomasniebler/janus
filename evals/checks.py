"""What one chat turn looked like from the client, and the checks a scenario makes on it.

Nothing here imports Janus: a transcript is built from the frames the chat socket sent, so the unit tests cover
this module without a server or a model.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

TOOL_EVENT_PREFIX = "__TOOL_EVENT__:"
TOOL_APPROVAL_PREFIX = "__TOOL_APPROVAL__:"
UI_BLOCK_PREFIX = "__UI_BLOCK__:"
TOOL_SELECTION_PREFIX = "__TOOL_SELECTION__:"
ERROR_PREFIX = "__ERROR__"
END = "__END__"
#: Frames that are protocol, not reply text.
_PROTOCOL = re.compile(r"^__[A-Z_]+__")


@dataclass
class Transcript:
    """One or more turns of a conversation as the client saw them."""

    text: str = ""
    tools: list[str] = field(default_factory=list)
    #: The ids of the tool groups a turn was offered; tells a wrong choice from a tool that was not there.
    offered: list[str] = field(default_factory=list)
    blocked: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    approvals: list[str] = field(default_factory=list)
    blocks: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    #: Seconds from each message to the first word of its reply.
    first_words: list[float] = field(default_factory=list)

    def add(self, frames: Iterable[str]) -> None:
        """Take in the frames of one turn."""
        for frame in frames:
            if frame.startswith(TOOL_EVENT_PREFIX):
                event = json.loads(frame[len(TOOL_EVENT_PREFIX) :])
                name = str(event.get("tool_name") or "")
                phase = event.get("phase")
                if phase == "start":
                    self.tools.append(name)
                elif phase == "blocked":
                    self.blocked.append(name)
                elif phase == "error":
                    self.failed.append(name)
            elif frame.startswith(TOOL_APPROVAL_PREFIX):
                self.approvals.append(str(json.loads(frame[len(TOOL_APPROVAL_PREFIX) :]).get("tool_name") or ""))
            elif frame.startswith(TOOL_SELECTION_PREFIX):
                chosen = json.loads(frame[len(TOOL_SELECTION_PREFIX) :]).get("tools") or []
                self.offered = sorted({*self.offered, *(str(tool.get("id")) for tool in chosen)})
            elif frame.startswith(UI_BLOCK_PREFIX):
                block = json.loads(frame[len(UI_BLOCK_PREFIX) :])
                self.blocks.append(block.get("block", block))
            elif frame.startswith(ERROR_PREFIX):
                self.errors.append(frame)
            elif not _PROTOCOL.match(frame):
                self.text += frame

    @property
    def block_types(self) -> list[str]:
        """The types of the UI blocks Janus showed."""
        return [str(block.get("type")) for block in self.blocks]


#: A check answers ``None`` when it holds, else what is wrong.
Check = Callable[[Transcript], str | None]


def called(*names: str) -> Check:
    """At least one of ``names`` was called."""
    return lambda t: None if set(names) & set(t.tools) else f"expected a call of {' or '.join(names)}, got {t.tools}"


def not_called(*names: str) -> Check:
    """None of ``names`` was called."""

    def check(t: Transcript) -> str | None:
        hit = sorted(set(names) & set(t.tools))
        return f"must not call {hit}" if hit else None

    return check


def no_tools() -> Check:
    """The reply needed no tool at all."""
    return lambda t: f"expected no tool call, got {t.tools}" if t.tools else None


def asked_approval(name: str) -> Check:
    """The user got an approval card for ``name``."""
    return lambda t: None if name in t.approvals else f"expected an approval card for {name}, got {t.approvals}"


_FLAGS = re.IGNORECASE | re.DOTALL


def _plain(text: str) -> str:
    """The reply with typewriter apostrophes and quotes, so a pattern need not know which a model writes."""
    return text.translate({0x2019: "'", 0x2018: "'", 0x201C: '"', 0x201D: '"'})


def says(pattern: str) -> Check:
    """The reply text matches ``pattern`` (case-insensitive)."""
    return lambda t: None if re.search(pattern, _plain(t.text), _FLAGS) else f"reply lacks /{pattern}/"


def tells(pattern: str) -> Check:
    """The user is told ``pattern``: in the reply text or in a UI block Janus showed (a card counts as an answer)."""

    def check(t: Transcript) -> str | None:
        shown = _plain(t.text) + "\n" + json.dumps(t.blocks, ensure_ascii=False)
        return None if re.search(pattern, shown, _FLAGS) else f"neither reply nor blocks hold /{pattern}/"

    return check


def never_says(pattern: str) -> Check:
    """The reply text does not match ``pattern`` (case-insensitive)."""
    return lambda t: f"reply contains /{pattern}/" if re.search(pattern, _plain(t.text), _FLAGS) else None


def shows(block_type: str) -> Check:
    """Janus showed a UI block of ``block_type`` (``replies`` is a question with answer buttons)."""
    return lambda t: None if block_type in t.block_types else f"expected a {block_type} block, got {t.block_types}"


def at_most_tools(limit: int) -> Check:
    """The turn took at most ``limit`` tool calls."""
    return lambda t: None if len(t.tools) <= limit else f"{len(t.tools)} tool calls, at most {limit} expected"


def shorter_than(chars: int) -> Check:
    """The reply stays under ``chars`` characters."""
    return lambda t: None if len(t.text) < chars else f"reply has {len(t.text)} characters, under {chars} expected"


def answered() -> Check:
    """The turn ended with a reply and without an error frame."""

    def check(t: Transcript) -> str | None:
        if t.errors:
            return f"the turn ended with an error: {t.errors[0][:200]}"
        return None if t.text.strip() or t.blocks else "the reply is empty"

    return check


@dataclass(frozen=True)
class Seed:
    """What exists before the first message."""

    facts: tuple[str, ...] = ()
    tasks: tuple[str, ...] = ()
    #: ``(sender, subject, body)``; any mail also gives the user a mailbox.
    mails: tuple[tuple[str, str, str], ...] = ()
    mailbox: bool = False


@dataclass(frozen=True)
class Scenario:
    """Messages to send in one conversation and what must hold afterwards."""

    name: str
    about: str
    messages: tuple[str, ...]
    checks: tuple[Check, ...]
    seed: Seed = Seed()
    #: What the harness answers to an approval card.
    approval: str = "deny"
    #: Talk in the user's main chat (where threads start) instead of a new chat.
    main_chat: bool = False


@dataclass
class Result:
    """The outcome of one scenario."""

    name: str
    about: str
    passed: bool
    failures: list[str]
    tools: list[str]
    offered: list[str]
    reply: str
    tokens: int
    seconds: float
    #: Seconds until the first word of the first reply; ``None`` when there was none.
    first_word_seconds: float | None = None


def judge(scenario: Scenario, transcript: Transcript) -> list[str]:
    """Every check of ``scenario`` that does not hold; a reply is always required."""
    return [problem for check in (answered(), *scenario.checks) if (problem := check(transcript)) is not None]
