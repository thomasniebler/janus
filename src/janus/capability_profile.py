"""Real per-user tool-capability signal for the plan-driven runtime.

Supersedes ``capabilities_from_registry_entries()`` (the decorative
union-of-declared-capabilities helper flagged in JAN-171): that helper granted
each requested tool exactly the capability it itself declared needing, so the
registry's ``missing_capability`` denial could never fire. It is the
*enablement* gate for mail/calendar/jira/github/linear/web-search tools (see
``enabled_when`` on the corresponding entries in ``agent_tools.py``).

What "real" means here: whether the user has an actual live connection for an
integration (an active ``EmailAccount``, an active ``PlannerAccount`` for a
calendar- or task-capable provider, an enabled WhatsApp account, configured
GitHub/Linear tokens, or a configured web search backend), not
whether some row's boolean column says so. A user who has never connected
Jira sees Jira tools denied with ``missing_capability``.

Memory, topic, and local-planner tools have no "connection" equivalent: the
single Janus agent always gets them (JAN-201), so their capabilities sit in
``ALWAYS_GRANTED_CAPABILITIES`` below and their registry entries have no
``enabled_when`` gate.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, cast

from sqlalchemy.orm import Session

from janus import models
from janus.services import azure_auth_service, drive_service, google_calendar_service, microsoft_auth_service
from janus.services.image_generation import is_image_generation_configured
from janus.services.self_evolution_service import is_enabled as self_evolution_enabled
from janus.services.web_search_service import is_web_search_configured

if TYPE_CHECKING:
    from janus.tool_registry import ToolRegistryEntry

#: Planner-account providers that back the "calendar" tool capability.
CALENDAR_PROVIDERS = frozenset(
    {models.Provider.GOOGLE_CALENDAR, models.Provider.GOOGLE_TASKS, models.Provider.MICROSOFT_CALENDAR}
)

#: Planner-account providers that back the "jira" (task-tracker) tool capability.
TASK_PROVIDERS = frozenset({models.Provider.JIRA})

#: Capabilities every user has regardless of connection state: either
#: Janus-owned local data/tools with no third-party integration to be
#: "connected" to (core, memory, topics, planner.local, coaches, triggers), or capabilities whose
#: real gate is deliberately left on ``enabled_when`` instead of moved here
#: (skills is admin-only; remote MCP tools are gated per-server by
#: ownership/enabled flags), so the capability-intersection tier must not
#: shadow those gates with a spurious ``missing_capability`` denial.
ALWAYS_GRANTED_CAPABILITIES = frozenset(
    {"core", "memory", "topics", "knowledge", "wiki", "planner.local", "coaches", "triggers", "skills", "mcp"}
)


#: Tools that work on the user's own Google or Microsoft connection -> the providers that can back them.
_ACCOUNT_TOOLS = {
    "calendar": frozenset({"google", "microsoft"}),
    "calendar.write": frozenset({"google"}),
    "drive": frozenset({"google"}),
    "drive.write": frozenset({"google"}),
}

#: Capabilities that each stand for one outside service; without it, the service's tools have nothing to work on.
_SERVICE_CAPABILITIES = frozenset({"microsoft", "azure", "jira", "whatsapp", "telegram", "github", "linear"})


def _drive_capability(db: Session, user: models.User) -> frozenset[str]:
    return frozenset({"drive"}) if drive_service.is_allowed(db, cast(int, user.id)) else frozenset()


def _calendar_write_capability(db: Session, user: models.User) -> frozenset[str]:
    allowed = google_calendar_service.is_allowed(db, cast(int, user.id))
    return frozenset({"calendar.write"}) if allowed else frozenset()


def user_connected_capabilities(db: Session, user: models.User) -> frozenset[str]:
    """Return the tool-registry capability ids this user has a live connection for."""
    capabilities = set(ALWAYS_GRANTED_CAPABILITIES)

    has_mail = (
        db.query(models.EmailAccount.id)
        .filter(models.EmailAccount.user_id == user.id, models.EmailAccount.is_active.is_(True))
        .first()
        is not None
    )
    if has_mail:
        capabilities.add("mail")
        # Classification rules act on incoming mail.
        capabilities.add("rules")

    has_calendar = (
        db.query(models.PlannerAccount.id)
        .filter(
            models.PlannerAccount.user_id == user.id,
            models.PlannerAccount.is_active.is_(True),
            models.PlannerAccount.provider.in_(CALENDAR_PROVIDERS),
        )
        .first()
        is not None
    )
    if has_calendar:
        capabilities.add("calendar")

    has_tasks = (
        db.query(models.PlannerAccount.id)
        .filter(
            models.PlannerAccount.user_id == user.id,
            models.PlannerAccount.is_active.is_(True),
            models.PlannerAccount.provider.in_(TASK_PROVIDERS),
        )
        .first()
        is not None
    )
    if has_tasks:
        capabilities.add("jira")

    capabilities |= _drive_capability(db, user) | _calendar_write_capability(db, user)

    has_whatsapp = (
        db.query(models.WhatsAppAccount.id)
        .filter(models.WhatsAppAccount.user_id == user.id, models.WhatsAppAccount.is_enabled.is_(True))
        .first()
        is not None
    )
    if has_whatsapp:
        # Stored WhatsApp conversations to read (JAN-347).
        capabilities.add("whatsapp")

    # A Telegram bot linked to the owner's own chat (JAN-405).
    if (
        db.query(models.TelegramBot.id)
        .filter(
            models.TelegramBot.user_id == user.id,
            models.TelegramBot.enabled.is_(True),
            models.TelegramBot.chat_id.is_not(None),
        )
        .first()
    ):
        capabilities.add("telegram")

    if has_calendar or has_tasks:
        capabilities.add("dashboard")

    settings = db.query(models.Settings).first()
    if settings is not None:
        if settings.github_token:
            capabilities.add("github")
        if settings.linear_api_key:
            capabilities.add("linear")
    if is_web_search_configured(settings):
        capabilities.add("web_search")
    if "github" in capabilities and "linear" in capabilities and self_evolution_enabled(db, user):
        # The owner's self-evolution switch is on and both integrations are configured (JAN-320).
        capabilities.add("self_evolution")
    if is_image_generation_configured(settings):
        # A capable cloud provider is chosen and its key is stored (JAN-253).
        capabilities.add("images")

    # One instance-wide Microsoft identity (like GitHub/Linear), usable only by admins:
    # see the ``microsoft.*`` entries in agent_tools.py.
    if user.is_admin and microsoft_auth_service.is_connected():
        capabilities.add("microsoft")

    if user.is_admin and azure_auth_service.is_enabled():
        capabilities.add("azure")

    return frozenset(capabilities)


def unavailable_tool_ids(
    db: Session, user: models.User, entries: Iterable[ToolRegistryEntry], connected: frozenset[str]
) -> frozenset[str]:
    """Return the tools of outside services that are not connected, which the UI leaves out.

    ``connected`` is the user's :func:`user_connected_capabilities`. A tool whose account is
    connected but still lacks a permission (Google Drive, calendar changes) is not in the result: the user
    can allow it.
    """
    connections = db.query(models.OAuthConnection).filter(models.OAuthConnection.user_id == user.id).all()
    providers = {connection.provider for connection in connections}

    def is_unavailable(entry: ToolRegistryEntry) -> bool:
        if set(entry.required_capabilities) <= connected:
            return False
        if entry.id in _ACCOUNT_TOOLS:
            return _ACCOUNT_TOOLS[entry.id].isdisjoint(providers)
        return not _SERVICE_CAPABILITIES.isdisjoint(entry.required_capabilities)

    return frozenset(entry.id for entry in entries if is_unavailable(entry))


__all__ = [
    "ALWAYS_GRANTED_CAPABILITIES",
    "CALENDAR_PROVIDERS",
    "TASK_PROVIDERS",
    "unavailable_tool_ids",
    "user_connected_capabilities",
]
