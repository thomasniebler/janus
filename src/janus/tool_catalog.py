"""Where each built-in registry entry sits on the Tools page: category, service and capability line.

The Tools page groups the entries into categories (Messaging, Planning, ...). Inside a category, entries
of one service share a card (``mail``, ``mail.send`` and ``mail.label`` are all the *Mailbox* card), and
each entry is one line of it. Policy stays per entry: this module only places entries, it never changes
what a tool may do. Table order is display order.

``tests/test_tool_catalog.py`` fails when a registry entry has no placement, so a new toolbox cannot
land without being filed.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ToolCategory:
    """One group on the Tools page."""

    id: str
    name: str
    description: str


@dataclass(frozen=True)
class ToolPlacement:
    """The category, service card and line label of one registry entry."""

    category: str
    service: str
    capability: str


CATEGORIES: tuple[ToolCategory, ...] = (
    ToolCategory("messaging", "Messaging", "Mail, chat apps and alerts to you"),
    ToolCategory("planning", "Planning", "Calendars, your own planner and task trackers"),
    ToolCategory("knowledge", "Knowledge & memory", "What Janus remembers, searches and reads up on"),
    ToolCategory("web", "Web", "Public web search and page reading"),
    ToolCategory("automation", "Automation", "Automations, mail rules, background steps and threads"),
    ToolCategory("developer", "Developer", "Code hosting, cloud resources, the shell and coding agents"),
    ToolCategory("janus", "Janus itself", "Character, skills, the interface, images and self-evolution"),
)

_P = ToolPlacement

#: Registry entry id -> placement. Order is display order within a category and within a service.
PLACEMENTS: dict[str, ToolPlacement] = {
    # Messaging
    "mail": _P("messaging", "Mailbox", "Read"),
    "mail.label": _P("messaging", "Mailbox", "Relabel"),
    "mail.send": _P("messaging", "Mailbox", "Send"),
    "mail.processing": _P("messaging", "Mailbox", "Process incoming mail"),
    "microsoft.mail": _P("messaging", "Outlook mail", "Read"),
    "microsoft.mail.send": _P("messaging", "Outlook mail", "Send"),
    "whatsapp": _P("messaging", "WhatsApp", "Read"),
    "whatsapp.send": _P("messaging", "WhatsApp", "Send"),
    "whatsapp.notify_me": _P("messaging", "WhatsApp", "Alerts to me"),
    "telegram.notify": _P("messaging", "Telegram", "Alerts to me"),
    "microsoft.teams": _P("messaging", "Microsoft Teams", "Read"),
    "microsoft.teams.send": _P("messaging", "Microsoft Teams", "Send"),
    # Planning
    "calendar": _P("planning", "Connected calendars", "Read events"),
    "calendar.write": _P("planning", "Connected calendars", "Change Google events"),
    "microsoft.calendar": _P("planning", "Connected calendars", "Read Outlook events"),
    "planner.local": _P("planning", "Your tasks and events", "Read"),
    "planner.local.write": _P("planning", "Your tasks and events", "Change"),
    "reminders": _P("planning", "Reminders", "Read and close"),
    "planner.suggestions": _P("planning", "Your tasks and events", "Read suggestions"),
    "planner.suggestions.review": _P("planning", "Your tasks and events", "Dismiss suggestions"),
    "planner.suggest": _P("planning", "Your tasks and events", "Suggest items"),
    "coaches": _P("planning", "Coaches", "Read"),
    "coaches.start": _P("planning", "Coaches", "Start one"),
    "jira": _P("planning", "Jira", "Read tasks"),
    "linear": _P("planning", "Linear", "Read and write"),
    # Knowledge & memory
    "memory": _P("knowledge", "Memory", "Read and write"),
    "topics": _P("knowledge", "Topics", "Read and write"),
    "artifacts": _P("knowledge", "Artifacts", "Read and write"),
    "knowledge": _P("knowledge", "Knowledge search", "Search"),
    "find": _P("knowledge", "Search everything", "Search"),
    "drive": _P("knowledge", "Google Drive", "Search and read"),
    "drive.write": _P("knowledge", "Google Drive", "Change Docs and Sheets"),
    "wiki": _P("knowledge", "Wiki", "Read"),
    "wiki.propose": _P("knowledge", "Wiki", "Propose edits"),
    "docs": _P("knowledge", "Janus documentation", "Read"),
    # Web
    "web_search": _P("web", "Web search", "Search"),
    "web_fetch": _P("web", "Web pages", "Read one page"),
    # Automation
    "triggers": _P("automation", "Automations", "Read and write"),
    "triggers.propose": _P("automation", "Automations", "Propose automations"),
    "trigger-history": _P("automation", "Automations", "Read history"),
    "rules": _P("automation", "Mail rules", "Read"),
    "rules.write": _P("automation", "Mail rules", "Manage"),
    "delegation": _P("automation", "Background steps", "Start and read"),
    "threads": _P("automation", "Threads", "Start, read, pass on, finish"),
    "conversations.start": _P("automation", "Threads", "Start from an automation"),
    # Developer
    "github": _P("developer", "GitHub", "Read and merge pull requests"),
    "github.issues": _P("developer", "GitHub", "Create issues"),
    "azure.resources": _P("developer", "Azure", "Read resources"),
    "shell": _P("developer", "Shell", "Run commands"),
    "coding_agents": _P("developer", "Coding agents", "Run"),
    # Janus itself
    "core": _P("janus", "Core tools", "Read"),
    "events": _P("janus", "System introspection", "Read"),
    "character": _P("janus", "Character", "Read state"),
    "character.propose": _P("janus", "Character", "Propose changes"),
    "skills": _P("janus", "Skill library", "Manage"),
    "self_evolution": _P("janus", "Self-evolution", "Run the loop"),
    "dashboard": _P("janus", "Dashboard", "Read and write"),
    "ui_actions": _P("janus", "Page", "Page actions"),
    "ui_blocks": _P("janus", "Page", "UI blocks"),
    "ui_introspection": _P("janus", "Page", "Read the open page"),
    "images": _P("janus", "Image generation", "Generate"),
}


def category_of(entry_id: str) -> str | None:
    """Return the category id of a placed entry, or ``None`` (remote tools and other unplaced entries have none)."""
    placement = PLACEMENTS.get(entry_id)
    return placement.category if placement else None


#: Where an entry that is not listed lands (it should not happen: a test requires every entry placed).
FALLBACK = ToolPlacement("janus", "Other tools", "Use")


def placement_for(entry_id: str, display_name: str | None = None) -> ToolPlacement:
    """Return the placement of a registry entry, or the fallback named after the entry."""
    placement = PLACEMENTS.get(entry_id)
    if placement is not None:
        return placement
    return ToolPlacement(FALLBACK.category, FALLBACK.service, display_name or entry_id)
