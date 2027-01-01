"""Ready-made automations the user starts from: each becomes a suggested automation to review, never a running one.

A template fixes the objective, the schedule or event and the tool list. Using one saves it as a ``proposed``
definition (``trigger_proposal_service``): disabled until the user approves it on its card, where a tool whose
Unattended switch is Off has to be allowed by hand. The user picks the template, so the limits on what Janus may
draft by itself (tool allowlist, drafts per day) do not apply; the rules of an ordinary definition do.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from janus import event_logger, models, tool_policy
from janus import trigger_definition_service as definitions
from janus.capability_profile import user_connected_capabilities
from janus.time_utils import to_naive_utc, utcnow
from janus.tool_registry import ToolRegistry

_SCHEDULE = models.TriggerDefinitionKind.SCHEDULE.value
_EVENT = models.TriggerDefinitionKind.EVENT.value
_AGENT = models.TriggerDefinitionOrigin.AGENT.value
_PROPOSED = models.TriggerProposalStatus.PROPOSED.value
_APPROVED = models.TriggerProposalStatus.APPROVED.value
_WEEKDAYS = [0, 1, 2, 3, 4]


@dataclass(frozen=True)
class Template:
    """One ready-made automation."""

    id: str
    name: str
    #: One or two sentences for the list and the review card: what it does and what it never does.
    summary: str
    objective: str
    tool_ids: tuple[str, ...]
    kind: str = _SCHEDULE
    schedule: dict[str, Any] | None = None
    event_type: str | None = None
    max_runs_per_hour: int | None = None


TEMPLATES: tuple[Template, ...] = (
    Template(
        id="unanswered-mail",
        name="Follow up on unanswered mail",
        summary=(
            "Every weekday morning Janus looks for important mail you still owe an answer and for your own"
            " questions nobody answered, and opens one chat with what to do next. It never sends mail itself:"
            " a reply leaves only when you press Send on its card in the chat."
        ),
        objective=(
            "Call list_waiting_mail. If both lists are empty, finish with one sentence and start no conversation.\n"
            "Otherwise pick at most five that matter most: important mail in for_me first, then for_them. Read each"
            " picked mail of for_me with get_email_detail, and check memory for what is known about the sender or"
            " the matter.\n"
            "Then start exactly one conversation titled 'Mail waiting for an answer'. For each picked mail write"
            " one line: who, what is open, and the answer or the reminder you suggest. Name each mail of for_me"
            " by its id ('mail 12'), so a reply can be drafted from that chat. Give options such as 'Draft the"
            " replies' and 'Not now'.\n"
            "Never send or draft mail in this run, and never relabel mail. If the same mail was in yesterday's"
            " conversation and nothing changed, say so in one line instead of repeating it."
        ),
        tool_ids=("core", "mail", "memory", "conversations.start"),
        schedule={"type": "daily", "time": "08:00", "days": _WEEKDAYS},
    ),
    Template(
        id="tomorrows-meetings",
        name="Prepare tomorrow's meetings",
        summary=(
            "Every weekday evening Janus reads tomorrow's calendar, looks up the recent mail and what it remembers"
            " for each meeting, and writes a short briefing as the run's result. It changes nothing."
        ),
        objective=(
            "List tomorrow's calendar events. Skip all-day events and blocks without other people.\n"
            "For each remaining meeting, search the mail of the last 14 days for its title and the people named"
            " in it, and check memory. Write per meeting: time, who, what it is about, what was last said, and"
            " what I should bring or decide. Three lines at most per meeting.\n"
            "If there is no meeting tomorrow, say so in one sentence. Change nothing and start no conversation."
        ),
        tool_ids=("core", "calendar", "mail", "memory"),
        schedule={"type": "daily", "time": "18:00", "days": _WEEKDAYS},
    ),
    Template(
        id="week-ahead",
        name="The week ahead",
        summary=(
            "Every Monday morning Janus reads your tasks and calendar and writes what is due this week, what"
            " clashes and what is overdue. It changes no task and no event."
        ),
        objective=(
            "Read my open tasks and this week's calendar events.\n"
            "Write: 1. tasks that are overdue, 2. tasks due this week by day, 3. days with more than five hours"
            " of meetings or two events at the same time, 4. one suggestion what to move or drop.\n"
            "Keep it under 200 words. Change nothing."
        ),
        tool_ids=("core", "planner.local", "calendar"),
        schedule={"type": "daily", "time": "07:30", "days": [0]},
    ),
    Template(
        id="calendar-clash",
        name="Warn me about calendar clashes",
        summary=(
            "When a new event appears in your calendar, Janus checks whether it overlaps another one and opens a"
            " chat only if it does. It never changes the calendar."
        ),
        objective=(
            "A new calendar event arrived (see the event). List my events of that day.\n"
            "If the new event overlaps another event that is not all-day, start one conversation titled 'Calendar"
            " clash' that names both events with their times and offers options such as 'Keep both' and 'Help me"
            " move one'. If nothing overlaps, finish with one sentence and start no conversation.\n"
            "Never change the calendar."
        ),
        tool_ids=("core", "calendar", "conversations.start"),
        kind=_EVENT,
        event_type="planner.calendar_event_created",
        max_runs_per_hour=10,
    ),
)

_BY_ID = {template.id: template for template in TEMPLATES}


class UnknownTemplateError(LookupError):
    """There is no such template, or the user has not connected what it needs."""


def _usable(template: Template, registry: ToolRegistry, connected: frozenset[str]) -> bool:
    """Whether every toolbox of the template exists and has its service connected."""
    entries = {entry.id: entry for entry in registry.entries()}
    return all(
        tool_id in entries and set(entries[tool_id].required_capabilities) <= connected for tool_id in template.tool_ids
    )


def _values(template: Template, timezone: str | None) -> dict[str, Any]:
    return definitions.normalize_definition_fields(
        name=template.name,
        objective=template.objective,
        tool_ids=list(template.tool_ids),
        kind=template.kind,
        schedule=template.schedule,
        tz_name=timezone,
        event_type=template.event_type,
        event_filter=None,
        max_runs_per_hour=template.max_runs_per_hour,
        llm_provider=None,
        llm_model=None,
    )


def _existing(db: Session, owner_id: int, template: Template) -> models.TriggerDefinition | None:
    """The user's automation made from this template that is still open, approved, or theirs after editing."""
    rows = db.scalars(select(models.TriggerDefinition).where(models.TriggerDefinition.user_id == owner_id))
    for row in rows:
        from_template = (row.proposal_source or {}).get("template") == template.id
        if from_template and row.proposal_status in (_PROPOSED, _APPROVED):
            return row
    return None


def available(db: Session, user: models.User, registry: ToolRegistry) -> list[dict[str, Any]]:
    """The templates this user can use, each with its tools and whether an unattended run may use them already."""
    connected = user_connected_capabilities(db, user)
    entries = {entry.id: entry for entry in registry.entries()}
    allowed = tool_policy.unattended_allowed_tool_ids(db, user.id, registry.entries())
    result = []
    for template in TEMPLATES:
        if not _usable(template, registry, connected):
            continue
        existing = _existing(db, user.id, template)
        result.append(
            {
                "id": template.id,
                "name": template.name,
                "summary": template.summary,
                "objective": template.objective,
                "kind": template.kind,
                "schedule": template.schedule,
                "event_type": template.event_type,
                "tools": [
                    {"id": tool_id, "name": entries[tool_id].display_name, "allowed": tool_id in allowed}
                    for tool_id in template.tool_ids
                ],
                "definition_id": existing.id if existing is not None else None,
                "status": existing.proposal_status if existing is not None else None,
            }
        )
    return result


def start(
    db: Session,
    user: models.User,
    template_id: str,
    registry: ToolRegistry,
    *,
    timezone: str | None = None,
    now: datetime | None = None,
) -> models.TriggerDefinition:
    """Save the template as a suggested automation of ``user``: disabled until they approve it.

    Raises:
        UnknownTemplateError: No such template, or a service it needs is not connected.
        TriggerDefinitionConflict: The user already has this template open or approved.
    """
    template = _BY_ID.get(template_id)
    if template is None or not _usable(template, registry, user_connected_capabilities(db, user)):
        raise UnknownTemplateError(template_id)
    existing = _existing(db, user.id, template)
    if existing is not None:
        raise definitions.TriggerDefinitionConflict(
            f"you already have this automation (#{existing.id}, {existing.proposal_status})"
        )
    values = _values(template, timezone)
    proposal = models.TriggerDefinition(
        user_id=user.id,
        origin=_AGENT,
        enabled=False,
        next_run_at=None,
        proposal_status=_PROPOSED,
        proposal_rationale=template.summary,
        proposed_at=to_naive_utc(now or utcnow()),
        proposal_source={
            "conversation_id": None,
            "untrusted_context": [],
            "injection_suspected": False,
            "template": template.id,
        },
        **values,
    )
    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    event_logger.log(
        models.EventType.INFO,
        "TriggerProposals",
        "trigger_proposal.created",
        {
            "definition_id": proposal.id,
            "user_id": user.id,
            "actor": "user",
            "old_status": None,
            "new_status": _PROPOSED,
            "template": template.id,
        },
    )
    return proposal
