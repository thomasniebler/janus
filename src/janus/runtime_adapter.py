"""Runtime adapter: inbound task/message -> plan step -> authorized toolset.

This module is the single production entrypoint that call sites (chat,
briefing, mail ingestion, and trigger-driven execution) should use to turn an
inbound task or message into a plan step, select an authorized, task-scoped
toolset via the existing :mod:`janus.tool_registry` / :func:`build_authorized_tool_set`
machinery, and perform a pre-execution policy/confirmation gate before any
tool is allowed to run.

Callers get:

* per-message (not per-conversation-cached) tool selection,
* a stable, auditable denial reason for every requested-but-not-selected
  tool (unknown tool, not allowlisted, disabled by context, missing
  capability, or awaiting confirmation), and
* a pre-execution confirmation gate for tools whose registry entry marks
  ``confirmation="required"`` (e.g. sending mail, writing to Jira/Linear/
  GitHub, or skill-library mutations) -- those tools are authorized in
  principle but withheld from the buildable toolset until the caller passes
  their id back in ``confirmed_tool_ids``, or (chat, JAN-254) passes an
  ``approval_gate`` that asks the user before each call.

Identity and system-prompt content never come from here: every surface renders
the user's character constitution (``janus.character``). See
``docs/docs/tech-spec/background-workers-runtime.md``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace

from langchain_core.tools import BaseTool
from sqlalchemy.orm import Session

from janus import injection_guard, models, outbound_guard
from janus.agent_toolboxes.shared import ToolContext, TurnTrace
from janus.agent_tools import DEFAULT_TOOL_REGISTRY
from janus.capability_profile import user_connected_capabilities
from janus.guarded_tools import (
    STUBBED_DENIAL_REASONS,
    ApprovalGate,
    ToolCallLog,
    ToolCallRecord,
    ToolWrapper,
    dry_run_stub,
    refusal_stub,
)
from janus.plan_graph import PlanStep, TaskContext
from janus.services import injection_classifier, skill_catalog_service
from janus.tool_policy import UNATTENDED_TASK_MODES, locked_reason
from janus.tool_registry import (
    ToolBuildContext,
    ToolRegistry,
    ToolRegistryEntry,
    ToolSelection,
    ToolSelectionDenial,
    ToolSelectionRequest,
)
from janus.toolset_selection import ToolsetChoice, narrow_selection

# Re-exported: callers and tests import the escalation names from here.
INJECTION_ESCALATED_TOOL_NAMES = injection_guard.INJECTION_ESCALATED_TOOL_NAMES
INJECTION_REFUSAL_REASON = injection_guard.INJECTION_REFUSAL_REASON
OBJECTIVE_CONTENT_TOOL_ID = injection_guard.OBJECTIVE_CONTENT_TOOL_ID

#: Default non-model tool allowlists for the supervised and system-pipeline
#: task modes. These are the "policy" half of tool authorization -- the model
#: only ever supplies ``requested_tool_ids``; it can never widen this
#: allowlist. The unattended modes (``trigger``, ``automation``,
#: ``delegated``) have no fixed list: their tools come from the user's
#: per-tool switch (``janus.tool_policy.unattended_tool_sets``, JAN-255) and
#: are always passed as an explicit ``allowed_tool_ids``.
TASK_MODE_ALLOWED_TOOL_IDS: dict[str, frozenset[str]] = {
    "chat": frozenset(
        {
            "core",
            "threads",  # enabled in the main chat and its threads only
            "events",
            "trigger-history",
            "mail",
            "mail.label",
            "mail.send",
            "whatsapp",
            "whatsapp.send",  # JAN-360: confirmation="required", so each call is approved.
            "calendar",
            "calendar.write",  # Google Calendar events; confirmation="required", so each call is approved.
            "jira",
            "planner.local",
            "planner.local.write",
            "reminders",
            "planner.suggestions",
            "planner.suggestions.review",
            "coaches",  # Read-only: plans, verdicts and changes of the owner's coaches.
            "coaches.start",  # Starts a coach; confirmation="required", so each call is approved.
            "drive.write",  # Google Docs and Sheets; confirmation="required", so each call is approved.
            "drive",  # Read-only Google Drive, once the owner allowed it under Connections.
            "dashboard",
            "github",
            "github.issues",  # Files issues; confirmation="required", so each call is approved.
            "linear",
            "web_search",
            "web_fetch",  # One explicit web page (JAN-329); confirmation="required", so each call is approved.
            "memory",
            "topics",
            "artifacts",  # What Janus made for the owner, with its versions.
            "knowledge",
            "find",  # One search over the sources this step may read anyway.
            "wiki",
            "wiki.propose",
            "triggers",
            # Chat only (JAN-235): Janus drafts automations the user approves;
            # also in tool_policy.LOCKED_UNATTENDED so no unattended run gets it.
            "triggers.propose",
            "rules",
            "rules.write",
            "delegation",
            "skills",
            "docs",  # Read-only, first-party documentation (JAN-297).
            "ui_actions",  # Page actions (JAN-251): client-side only, chat only (also in LOCKED_UNATTENDED).
            "ui_blocks",  # Generative UI blocks (JAN-252): display only, chat only (also in LOCKED_UNATTENDED).
            "images",  # Cloud image generation (JAN-253): chat only (also in LOCKED_UNATTENDED).
            "ui_introspection",  # Reads the user's open page (JAN-284), chat only (also in LOCKED_UNATTENDED).
            "self_evolution",  # Self-evolution loop (JAN-320): asks per call in chat; unattended per its own switch.
            # Adaptive character state (JAN-301): read it; propose changes in chat only (LOCKED_UNATTENDED).
            "character",
            "character.propose",
            "shell",  # Shell commands (JAN-353): operator opt-in, admins only, each call approved in chat.
            "coding_agents",  # Local coding-agent CLIs (JAN-403): operator opt-in, admins only, approved per call.
            "microsoft.mail",  # Microsoft 365 and Azure: admins only, once connected; sends ask in chat.
            "microsoft.calendar",
            "microsoft.teams",
            "microsoft.mail.send",
            "microsoft.teams.send",
            "azure.resources",
        }
    ),
    "briefing": frozenset({"core", "calendar", "jira", "dashboard", "topics", "knowledge", "wiki"}),
    "digest": frozenset({"core", "calendar", "jira", "dashboard", "topics", "knowledge", "wiki"}),
    "ingestion": frozenset({"core", "mail", "planner.local", "topics"}),
}

#: Every task mode the adapter can authorize, for callers that validate a mode name.
KNOWN_TASK_MODES: frozenset[str] = frozenset(TASK_MODE_ALLOWED_TOOL_IDS) | UNATTENDED_TASK_MODES

#: Registry confirmation levels that must be explicitly confirmed by the
#: caller before the adapter will build the tool, regardless of whether the tool was otherwise authorized.
_CONFIRMATION_GATED_LEVELS = {"required"}

#: Individual tool *names* withheld per task mode even when their registry
#: entry is authorized. Registry entries are whole toolboxes, so this is the
#: finer-grained fence for the ``confirmation="recommended"`` toolboxes a
#: human-absent mode may reach (JAN-193): a trigger may add, update and merge
#: memory facts but not delete them, and may toggle dashboard widgets but not
#: rewrite or erase widget prompt overrides -- a persisted prompt is a durable
#: steering channel for later LLM runs (and a user-authored one, when
#: cleared), too consequential to change with no human watching.
TRIGGER_WITHHELD_TOOL_NAMES_BY_ENTRY: dict[str, frozenset[str]] = {
    "memory": frozenset({"delete_fact"}),
    "dashboard": frozenset({"set_dashboard_widget_prompt", "clear_dashboard_widget_prompt"}),
}
TASK_MODE_WITHHELD_TOOL_NAMES: dict[str, frozenset[str]] = {
    "trigger": frozenset().union(*TRIGGER_WITHHELD_TOOL_NAMES_BY_ENTRY.values()),
}


@dataclass(frozen=True)
class PreparedStep:
    """The result of adapting an inbound task/message into an authorized, policy-checked plan step.

    ``tools`` only ever contains tools that are allowlisted, capability-
    satisfied, enabled for this context, *and* not withheld by
    the confirmation gate -- nothing else should be handed to an LLM tool
    loop.
    """

    task: TaskContext
    step: PlanStep
    selection: ToolSelection
    tools: tuple[BaseTool, ...]
    awaiting_confirmation_tool_ids: tuple[str, ...] = ()
    #: Records refused and failed tool calls made during the step (see
    #: ``refusal_stubs`` / ``guard_tool_errors`` on :meth:`RuntimeAdapter.prepare_step`).
    call_log: ToolCallLog = field(default_factory=lambda: ToolCallLog())
    #: Successful tool calls of this step, untrusted reads, and prompt-injection
    #: detections (JAN-127); also reachable from tools as ``ToolContext.turn_trace``.
    trace: TurnTrace = field(default_factory=TurnTrace)
    #: Registry entry id of every offered tool (and refusal stub) by tool name,
    #: so streamed tool-call events can name the capability (JAN-249).
    tool_ids_by_name: Mapping[str, str] = field(default_factory=dict)
    #: The tools of the toolboxes ``toolset`` left out, by registry id; built only with ``build_left_out``.
    left_out_tools: Mapping[str, tuple[BaseTool, ...]] = field(default_factory=dict)
    toolset: ToolsetChoice | None = None  # the brain-selected toolset and why (JAN-300)

    @property
    def left_out_ids_by_name(self) -> dict[str, str]:
        """Registry entry id of every tool in :attr:`left_out_tools` by tool name."""
        return {tool.name: tool_id for tool_id, tools in self.left_out_tools.items() for tool in tools}

    @property
    def denials(self) -> tuple[ToolSelectionDenial, ...]:
        """Return the full, auditable set of denial reasons for this step."""
        return self.selection.denials


class RuntimeAdapter:
    """Adapts inbound tasks/messages into authorized, policy-checked plan steps.

    One adapter instance is scoped to a single request/message: construct it
    with the request's ``db`` session and authenticated ``user`` and call
    :meth:`prepare_step` once per message/trigger/ingestion decision.
    """

    def __init__(self, db: Session, user: models.User, *, registry: ToolRegistry | None = None) -> None:
        """Bind the adapter to a database session, user, and tool registry."""
        self.db = db
        self.user = user
        self.registry = registry if registry is not None else DEFAULT_TOOL_REGISTRY

    def prepare_step(  # noqa: C901
        self,
        *,
        task_id: str,
        objective: str,
        requested_tool_ids: Sequence[str] = (),
        task_mode: str = "chat",
        step_id: str | None = None,
        allowed_tool_ids: frozenset[str] | None = None,
        granted_capabilities: frozenset[str] = frozenset(),
        confirmed_tool_ids: frozenset[str] = frozenset(),
        conversation_id: int | None = None,
        blocked_tool_ids: frozenset[str] | None = None,
        refusal_stubs: bool = False,
        guard_tool_errors: bool = False,
        model_choice: object | None = None,
        scan_objective: bool = False,
        trigger_id: str | None = None,
        approval_gate: ApprovalGate | None = None,
        turn_guard: Callable[[BaseTool, str, ToolCallLog], BaseTool] | None = None,
        page_actions: object | None = None,
        ui_blocks: object | None = None,
        ui_introspection: object | None = None,
        toolset: ToolsetChoice | None = None,
        build_left_out: bool = False,
        unattended_allow_all: bool = False,
        trusted_text: str | Callable[[], str] = "",
        dry_run: bool = False,
    ) -> PreparedStep:
        """Turn one inbound task/message into an authorized, gated plan step.

        ``requested_tool_ids`` models what the calling surface (chat model,
        briefing generator, ingestion classifier, trigger handler) *wants*
        for this step; ``allowed_tool_ids``/``granted_capabilities`` are the
        non-model policy inputs the model can never widen. Tools whose
        registry entry requires confirmation are authorized but withheld
        from ``tools`` until their id appears in ``confirmed_tool_ids`` --
        callers should surface ``awaiting_confirmation_tool_ids`` to the user
        (or an automation's approval log) and re-call with the confirmation
        once granted.

        ``blocked_tool_ids`` replaces the registry default of which entries
        need confirmation (entries marked ``confirmation="required"``) with
        the owner's tool policy. With ``refusal_stubs``, requested tools denied
        for a reason in :data:`STUBBED_DENIAL_REASONS` are still offered, but
        answer ``BLOCKED: ...`` and are recorded in ``call_log`` instead of
        silently disappearing. With ``guard_tool_errors``, a tool that raises
        returns ``ERROR: ...`` to the model (and is logged) instead of
        aborting the whole run. ``trigger_id`` names the durable trigger run
        this step belongs to (see ``ToolBuildContext.trigger_id``).

        With ``approval_gate`` (chat only, JAN-254), an entry that needs
        confirmation and is not in ``confirmed_tool_ids`` is built anyway and
        each of its tools is wrapped (outermost) by the gate, which runs the call only once the user
        approved it; it is listed in the selection but not in ``authorized_tool_ids`` (nothing it
        spawns inherits it). ``turn_guard`` (chat) wraps every tool inside the gate.
        ``page_actions`` (chat only, JAN-251) is the turn's page-action
        channel for the ``ui_actions`` tools (``ToolContext.page_actions``);
        ``ui_blocks`` (chat only, JAN-252) the turn's ``render_ui`` collector;
        ``ui_introspection`` (chat only, JAN-284) the connection's broker for
        the ``ui_introspection`` tools (``ToolContext.ui_introspection``).

        Every built tool is traced (JAN-127): successful calls land in
        ``PreparedStep.trace``; output of ``reads_untrusted_content`` entries is
        spotlighted and scanned for prompt injections; after a detection,
        consequential tools answer ``BLOCKED`` for the rest of the step. With
        ``scan_objective`` (unattended callers only -- never chat, whose
        objective is the user's own message), the objective's embedded
        ``<event_data>``/``<email_content>``/``<prepared_context>`` blocks are scanned up front.
        ``toolset`` (JAN-300), the brain's untrusted pick, can only remove authorized entries
        (``toolset_selection.narrow``, before the confirmation gate); see ``PreparedStep.toolset``.
        With ``build_left_out`` (chat), the toolboxes that pick left out are built too, wrapped exactly like the
        offered ones, and returned in ``PreparedStep.left_out_tools`` for ``request_tools``.
        ``unattended_allow_all`` (JAN-359) sets ``ToolBuildContext.unattended_allow_all``.

        ``trusted_text`` is what the user wrote for this step (their chat messages and steers, or their
        own definition's objective; a callable is read at every send): a tool that messages a person may
        reach only recipients named there or the user's own addresses, unless the user approves that call
        on its card (``outbound_guard``). With ``approval_gate``, a call to another recipient shows that card
        also when the tool otherwise runs without asking.
        """
        effective_allowed = (
            allowed_tool_ids if allowed_tool_ids is not None else TASK_MODE_ALLOWED_TOOL_IDS.get(task_mode, frozenset())
        )
        deduped_requested = tuple(dict.fromkeys(requested_tool_ids))

        task = TaskContext(task_id=task_id, objective=objective, task_mode=task_mode)
        step = PlanStep(
            step_id=step_id or f"{task_id}::step-1",
            objective=objective,
            required_tool_ids=deduped_requested,
        )

        selection_request = ToolSelectionRequest(
            task_id=task_id,
            requested_tool_ids=deduped_requested,
            allowed_tool_ids=frozenset(effective_allowed),
            granted_capabilities=frozenset(granted_capabilities),
        )

        # Computed once here and reused by every registry entry's enabled_when
        # for this step (via ToolContext), instead of each gated entry
        # recomputing it independently -- avoids both the per-entry query
        # fan-out and a cross-entry inconsistency if connection state changed
        # mid-sweep. This is real per-user connection state, not the caller's
        # `granted_capabilities` policy input: enabled_when must stay
        # fail-closed against what's actually connected, not spoofable by a
        # caller-supplied capability set (which remains its own, separately
        # testable tier -- see ToolRegistry.authorize()'s missing_capability check).
        connected_capabilities = user_connected_capabilities(self.db, self.user)

        trace = TurnTrace()
        audit: dict[str, object] = {
            "user_id": self.user.id,
            "task_id": task.task_id,
            "step_id": step.step_id,
            "task_mode": task_mode,
        }
        classifier = injection_classifier.for_user(self.db, self.user.id, audit)
        if scan_objective:
            injection_guard.scan_objective(objective, trace, audit, classifier)

        tool_context = ToolContext(
            db=self.db,
            user=self.user,
            conversation_id=conversation_id,
            connected_capabilities=connected_capabilities,
            turn_trace=trace,
            page_actions=page_actions,
            ui_blocks=ui_blocks,
            ui_introspection=ui_introspection,
            trigger_id=trigger_id,
        )
        build_context = ToolBuildContext(
            tool_context=tool_context,
            skill_catalog=skill_catalog_service,
            model_choice=model_choice,
            task_id=task.task_id,
            step_id=step.step_id,
            task_mode=task_mode,
            trigger_id=trigger_id,
            unattended_allow_all=unattended_allow_all and task_mode in UNATTENDED_TASK_MODES,
        )

        authorized_selection = self.registry.authorize(build_context, selection_request)
        # Only narrows (JAN-300).
        raw_selection, effective_toolset = narrow_selection(toolset, authorized_selection)

        confirmed_entries = []
        gated_ids: set[str] = set()
        awaiting_confirmation: list[str] = []
        confirmation_denials: list[ToolSelectionDenial] = []

        def needs_confirmation(entry: ToolRegistryEntry) -> bool:
            if blocked_tool_ids is not None:
                return entry.id in blocked_tool_ids
            return entry.confirmation in _CONFIRMATION_GATED_LEVELS

        def asks_first(entry: ToolRegistryEntry) -> bool:
            return needs_confirmation(entry) and entry.id not in confirmed_tool_ids

        for entry in raw_selection.entries:
            if asks_first(entry):
                if approval_gate is not None:
                    gated_ids.add(entry.id)
                    confirmed_entries.append(entry)
                    continue
                awaiting_confirmation.append(entry.id)
                confirmation_denials.append(ToolSelectionDenial(entry.id, "confirmation_required"))
                continue
            confirmed_entries.append(entry)

        # Builders see exactly what this step was granted, so a toolbox that
        # spawns further work (``delegation``) can clamp it to the parent.
        # Chat-only (locked) entries never count as granted to anything spawned.
        build_context = replace(
            build_context,
            authorized_tool_ids=frozenset(
                entry.id for entry in confirmed_entries if entry.id not in gated_ids and locked_reason(entry.id) is None
            ),
        )
        withheld_names = TASK_MODE_WITHHELD_TOOL_NAMES.get(task_mode, frozenset())
        recipients = outbound_guard.recipient_checker(self.db, self.user, trusted_text)
        call_log = ToolCallLog()
        wrap = ToolWrapper(
            build_context=build_context,
            trace=trace,
            log=call_log,
            audit=audit,
            classifier=classifier,
            recipients=recipients,
            withheld_names=withheld_names,
            guard_errors=guard_tool_errors,
            turn_guard=turn_guard,
            approval_gate=approval_gate,
        )
        tools: list[BaseTool] = []
        tool_ids_by_name: dict[str, str] = {}
        for entry in confirmed_entries:
            if dry_run and entry.operation != "read":
                # A trial (``dry_run``): only reading toolboxes run; the rest record their calls.
                for tool in entry.builder(build_context):
                    if tool.name not in withheld_names:
                        tool_ids_by_name[tool.name] = entry.id
                        tools.append(dry_run_stub(tool, entry.id, call_log))
                continue
            for tool in wrap.build(entry, gated=entry.id in gated_ids):
                tool_ids_by_name[tool.name] = entry.id
                tools.append(tool)
        left_out = (
            wrap.build_left_out(
                authorized_selection.entries,
                offered_ids={entry.id for entry in raw_selection.entries},
                gated_ids={entry.id for entry in authorized_selection.entries if asks_first(entry)},
            )
            if build_left_out
            else {}
        )
        if refusal_stubs:
            entries_by_id = {entry.id: entry for entry in self.registry.entries()}
            offered = {tool.name for tool in tools}
            for denial in (*raw_selection.denials, *confirmation_denials):
                denied = entries_by_id.get(denial.tool_id)
                if denied is None or denial.reason not in STUBBED_DENIAL_REASONS:
                    continue
                try:
                    denied_tools = list(denied.builder(build_context))
                except Exception:  # noqa: BLE001 - an unbuildable toolbox simply gets no stub
                    continue
                for tool in denied_tools:
                    if tool.name in offered:
                        continue
                    offered.add(tool.name)
                    tool_ids_by_name[tool.name] = denied.id
                    tools.append(refusal_stub(tool, denied.id, denial.reason, call_log, self.user.id, denied.docs_ref))

        final_selection = ToolSelection(
            entries=tuple(confirmed_entries),
            denials=raw_selection.denials + tuple(confirmation_denials),
        )

        return PreparedStep(
            task=task,
            step=step,
            selection=final_selection,
            tools=tuple(tools),
            awaiting_confirmation_tool_ids=tuple(awaiting_confirmation),
            call_log=call_log,
            trace=trace,
            tool_ids_by_name=tool_ids_by_name,
            left_out_tools=left_out,
            toolset=effective_toolset,
        )


__all__ = [
    "ApprovalGate",
    "INJECTION_ESCALATED_TOOL_NAMES",
    "INJECTION_REFUSAL_REASON",
    "OBJECTIVE_CONTENT_TOOL_ID",
    "PreparedStep",
    "RuntimeAdapter",
    "STUBBED_DENIAL_REASONS",
    "ToolCallLog",
    "ToolCallRecord",
    "KNOWN_TASK_MODES",
    "TASK_MODE_ALLOWED_TOOL_IDS",
    "TASK_MODE_WITHHELD_TOOL_NAMES",
    "TRIGGER_WITHHELD_TOOL_NAMES_BY_ENTRY",
]
