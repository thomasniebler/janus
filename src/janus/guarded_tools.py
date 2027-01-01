"""What wraps a registry tool before a model may call it.

The runtime adapter authorizes toolboxes; :class:`ToolWrapper` builds their tools with the call log, the recipient
check, the prompt-injection scan and escalation, error reporting, the chat turn's own guard and the approval card.
A toolbox that joins a reply late (``request_tools``) is wrapped by the same object, so nothing is missing there.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Collection, Iterable, Mapping
from contextlib import nullcontext
from dataclasses import dataclass, field
from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from sqlalchemy.orm import Session

from janus import database, event_logger, injection_guard, models, outbound_guard
from janus.agent_toolboxes.shared import TurnToolCall, TurnTrace, is_human_approved_call
from janus.services import tool_call_events
from janus.services.injection_classifier import InjectionClassifier
from janus.tool_registry import ToolBuildContext, ToolRegistryEntry

#: Denial reasons for which a requested tool is still offered to the model as a
#: refusal stub (JAN-229): the tool exists and was asked for, but policy or a
#: missing connection keeps it from running. ``unknown_tool``/``not_allowlisted``
#: are not stubbed -- there is nothing meaningful to call.
STUBBED_DENIAL_REASONS = frozenset({"confirmation_required", "missing_capability", "disabled_by_context"})

_REFUSAL_EXPLANATIONS = {
    "confirmation_required": (
        "the user has switched it off for unattended runs (Settings -> Tools & Safety) and nobody is here to allow it"
    ),
    "missing_capability": "the integration it needs is not connected",
    "disabled_by_context": "it is not available in this context",
}


@dataclass
class ToolCallRecord:
    """One refused or failed tool call, for the run's audit trail."""

    tool_name: str
    tool_id: str
    outcome: str
    detail: str


@dataclass
class ToolCallLog:
    """Mutable per-step record of refused and failed tool calls."""

    records: list[ToolCallRecord] = field(default_factory=list)

    def refused(self) -> list[ToolCallRecord]:
        """Return calls refused by policy or missing connections."""
        return [record for record in self.records if record.outcome == "refused"]

    def failed(self) -> list[ToolCallRecord]:
        """Return calls that raised while running."""
        return [record for record in self.records if record.outcome == "failed"]

    def recorded(self) -> list[ToolCallRecord]:
        """Return calls a trial run recorded instead of running."""
        return [record for record in self.records if record.outcome == "dry_run"]


def _clone_tool(tool: BaseTool, func: Callable[..., Any]) -> BaseTool:
    """Build a tool with the same name, description, and arguments that runs ``func``."""
    return StructuredTool.from_function(
        func=func,
        name=tool.name,
        description=tool.description,
        args_schema=tool.args_schema,
        infer_schema=False,
    )


def refusal_stub(
    tool: BaseTool, tool_id: str, reason: str, log: ToolCallLog, user_id: int, docs_ref: str | None = None
) -> BaseTool:
    """Return a stand-in for a denied tool that answers why it did not run (and logs that it was called)."""
    explanation = _REFUSAL_EXPLANATIONS.get(reason, reason)
    message = f"BLOCKED: {tool.name} was not run because {explanation}. Nothing was changed."
    if docs_ref:
        # Lets Janus (or the user) look up why with read_doc (JAN-297).
        message += f" See the docs: {docs_ref}."

    def refuse(**_kwargs: object) -> str:
        log.records.append(ToolCallRecord(tool.name, tool_id, "refused", reason))
        event_logger.log(
            models.EventType.WARNING,
            "RuntimeAdapter",
            f"Refused tool call {tool.name}",
            {"user_id": user_id, "tool_id": tool_id, "reason": reason},
            user_id=user_id,
        )
        return message

    return _clone_tool(tool, refuse)


#: How much of a recorded call's arguments a trial run keeps.
DRY_RUN_ARGS_MAX_CHARS = 400


def dry_run_stub(tool: BaseTool, tool_id: str, log: ToolCallLog) -> BaseTool:
    """Return a stand-in for a tool of a trial run: it records the call and changes nothing."""

    def record(**kwargs: object) -> str:
        given = {name: value for name, value in kwargs.items() if value is not None}  # unset optional arguments
        shown = json.dumps(tool_call_events.redact(given), ensure_ascii=False, default=str, sort_keys=True)
        if len(shown) > DRY_RUN_ARGS_MAX_CHARS:
            shown = shown[: DRY_RUN_ARGS_MAX_CHARS - 1] + "…"
        log.records.append(ToolCallRecord(tool.name, tool_id, "dry_run", shown))
        return (
            f"TRIAL RUN: {tool.name} was not run and nothing was changed. The call is recorded for the user. "
            "Go on as if it had worked, and say in your answer that this was a trial."
        )

    return _clone_tool(tool, record)


def _traced(
    tool: BaseTool,
    entry: ToolRegistryEntry,
    trace: TurnTrace,
    log: ToolCallLog,
    audit: dict[str, object],
    classifier: InjectionClassifier | None = None,
    recipients: Callable[[str, Mapping[str, object]], list[str]] | None = None,
    db: Session | None = None,
) -> BaseTool:
    """Run calls one at a time on ``db``, record them, check recipients, scan untrusted output and escalate.

    See ``outbound_guard`` for the recipients and ``injection_guard`` for the scan.
    """
    escalates = injection_guard.escalates_on_injection(entry, tool)
    checks_recipients = recipients is not None and tool.name in outbound_guard.RECIPIENT_TOOL_NAMES

    def run(**kwargs: Any) -> Any:
        if checks_recipients and recipients is not None and not is_human_approved_call():
            untrusted = recipients(tool.name, kwargs)
            if untrusted:
                reason = outbound_guard.UNTRUSTED_RECIPIENT_REASON
                log.records.append(ToolCallRecord(tool.name, entry.id, "refused", reason))
                event_logger.log(
                    models.EventType.WARNING,
                    "OutboundGuard",
                    f"Refused tool call {tool.name}: recipient not named by the user",
                    {**audit, "tool_id": entry.id, "reason": reason, "recipients": len(untrusted)},
                )
                return outbound_guard.refusal_message(tool.name, untrusted)
        if trace.injection_suspected():
            lowered = injection_guard.lowers_mail_priority(tool.name, kwargs)
            if escalates or lowered:
                log.records.append(
                    ToolCallRecord(tool.name, entry.id, "refused", injection_guard.INJECTION_REFUSAL_REASON)
                )
                injection_guard.log_refusal(audit, entry.id, tool.name)
                return injection_guard.refusal_message(tool.name, lowered_priority=lowered and not escalates)
        # The model may call several tools at once, each on its own worker thread, and they share one session.
        with database.exclusive_session(db) if db is not None else nullcontext():
            result = tool.invoke(kwargs)
        if not injection_guard.reads_untrusted_content(entry, tool.name):
            trace.record(TurnToolCall(entry.id, tool.name))
            return result
        spotlighted, scan = injection_guard.scan_result(entry, tool.name, result, classifier)
        trace.record(TurnToolCall(entry.id, tool.name, True, scan.rules))
        if scan.suspected:
            injection_guard.log_detection(audit, entry.id, tool.name, scan)
        return spotlighted

    return _clone_tool(tool, run)


def _guarded(tool: BaseTool, tool_id: str, log: ToolCallLog) -> BaseTool:
    def run(**kwargs: Any) -> Any:
        try:
            return tool.invoke(kwargs)
        except Exception as error:  # noqa: BLE001 - reported to the model instead of aborting the run
            detail = str(error).strip() or error.__class__.__name__
            log.records.append(ToolCallRecord(tool.name, tool_id, "failed", detail))
            return f"ERROR: {tool.name} failed: {detail}"

    return _clone_tool(tool, run)


def _asks_for_unnamed_recipient(
    tool: BaseTool, asking: BaseTool, recipients: Callable[[str, Mapping[str, object]], list[str]]
) -> BaseTool:
    """Return ``tool``, answered by ``asking`` (its approval-gated twin) when the user never named the recipient.

    A tool set to *Always allow* would refuse such a call and make the user write the recipient out;
    the card shows it instead.
    """

    def run(callbacks: Any = None, **kwargs: Any) -> Any:
        if recipients(tool.name, kwargs) and isinstance(asking, StructuredTool) and asking.func is not None:
            return asking.func(callbacks=callbacks, **kwargs)
        return tool.invoke(kwargs)

    return _clone_tool(tool, run)


#: Wraps one tool of a confirmation-required entry so each call waits for the
#: user's approval (``services/tool_approval.ToolApprovalBroker.gate``, JAN-254).
ApprovalGate = Callable[[BaseTool, ToolRegistryEntry, ToolCallLog, TurnTrace], BaseTool]

#: Wraps a tool inside the approval gate (chat: ``TurnControl.guard``).
TurnGuard = Callable[[BaseTool, str, ToolCallLog], BaseTool]


@dataclass(frozen=True)
class ToolWrapper:
    """Builds the tools of authorized toolboxes for one step, each with every guard of that step."""

    build_context: ToolBuildContext
    trace: TurnTrace
    log: ToolCallLog
    audit: dict[str, object]
    classifier: InjectionClassifier | None
    recipients: Callable[[str, Mapping[str, object]], list[str]]
    withheld_names: frozenset[str]
    guard_errors: bool
    turn_guard: TurnGuard | None
    approval_gate: ApprovalGate | None

    def build(self, entry: ToolRegistryEntry, *, gated: bool) -> list[BaseTool]:
        """Return the entry's tools; with ``gated`` each call waits for the approval card."""
        return [
            self._wrap(tool, entry, gated)
            for tool in entry.builder(self.build_context)
            if tool.name not in self.withheld_names
        ]

    def build_left_out(
        self, entries: Iterable[ToolRegistryEntry], *, offered_ids: Collection[str], gated_ids: Collection[str]
    ) -> dict[str, tuple[BaseTool, ...]]:
        """Return the tools of the authorized ``entries`` that are not offered, by id.

        An entry that needs approval is left out altogether when nobody can give it.
        """
        return {
            entry.id: tuple(self.build(entry, gated=entry.id in gated_ids))
            for entry in entries
            if entry.id not in offered_ids and (self.approval_gate is not None or entry.id not in gated_ids)
        }

    def _wrap(self, tool: BaseTool, entry: ToolRegistryEntry, gated: bool) -> BaseTool:
        db = self.build_context.tool_context.db
        built = _traced(tool, entry, self.trace, self.log, self.audit, self.classifier, self.recipients, db)
        if self.guard_errors:
            built = _guarded(built, entry.id, self.log)
        if self.turn_guard is not None:
            built = self.turn_guard(built, entry.id, self.log)
        if self.approval_gate is None:
            return built
        asking = self.approval_gate(built, entry, self.log, self.trace)
        if gated:
            return asking
        if tool.name in outbound_guard.RECIPIENT_TOOL_NAMES:
            return _asks_for_unnamed_recipient(built, asking, self.recipients)
        return built


__all__ = [
    "STUBBED_DENIAL_REASONS",
    "ApprovalGate",
    "ToolCallLog",
    "ToolCallRecord",
    "ToolWrapper",
    "refusal_stub",
]
