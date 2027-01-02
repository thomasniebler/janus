"""The tools Janus offers as an MCP server: read-only views of the owner's tasks, memory and stored items."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from janus.services import find
from janus.services.local_planner_service import LocalPlannerService
from janus.services.memory_service import MemoryService

#: What ``search`` looks through: the sources the web app's search field uses, answered without a model.
SEARCH_SOURCES = ("mail", "tasks", "topics")
MAX_TASKS = 200
MAX_FACTS = 100


class BadArguments(ValueError):
    """The caller's arguments do not fit the tool; the message goes back to the calling model."""


@dataclass(frozen=True)
class Tool:
    """One offered tool: what a client lists, and the function that answers a call."""

    name: str
    title: str
    description: str
    properties: dict[str, dict[str, Any]]
    run: Callable[[Session, int, dict[str, Any]], str]
    required: tuple[str, ...] = ()

    def listing(self) -> dict[str, Any]:
        """The entry ``tools/list`` shows."""
        schema: dict[str, Any] = {"type": "object", "properties": self.properties, "additionalProperties": False}
        if self.required:
            schema["required"] = list(self.required)
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "inputSchema": schema,
            "annotations": {"readOnlyHint": True, "openWorldHint": False},
        }


def _limit(arguments: dict[str, Any], default: int, most: int) -> int:
    value = arguments.get("limit", default)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise BadArguments("limit must be a whole number of at least 1")
    return min(value, most)


def _text(arguments: dict[str, Any], name: str, *, required: bool) -> str:
    value = arguments.get(name, "")
    if not isinstance(value, str):
        raise BadArguments(f"{name} must be text")
    if required and not value.strip():
        raise BadArguments(f"{name} is needed")
    return value.strip()


def _day(value: Any) -> str:
    return value.date().isoformat() if value is not None else ""


def _list_tasks(db: Session, user_id: int, arguments: dict[str, Any]) -> str:
    include_done = arguments.get("include_done", False)
    if not isinstance(include_done, bool):
        raise BadArguments("include_done must be true or false")
    limit = _limit(arguments, 50, MAX_TASKS)
    tasks = LocalPlannerService(db).list_tasks(user_id, include_completed=include_done, limit=limit)[:limit]
    if not tasks:
        return "No tasks."
    lines = []
    for task in tasks:
        due = f", due {_day(task['due_at'])}" if task.get("due_at") else ""
        lines.append(f"- [{task['status']}] {task['title']}{due}")
    return "\n".join(lines)


def _search_memory(db: Session, user_id: int, arguments: dict[str, Any]) -> str:
    query = _text(arguments, "query", required=False)
    limit = _limit(arguments, 20, MAX_FACTS)
    # A read from outside is no sign that Janus itself still uses the fact, so it does not count as one.
    facts = MemoryService(db).list_facts(user_id, query=query or None, limit=limit, touch_accessed=False)
    if not facts:
        return "Nothing remembered for that." if query else "Nothing remembered yet."
    return "\n".join(f"- {fact.summary}" for fact in facts)


def _search(db: Session, user_id: int, arguments: dict[str, Any]) -> str:
    query = _text(arguments, "query", required=True)
    limit = _limit(arguments, find.DEFAULT_LIMIT, find.MAX_LIMIT)
    try:
        result = find.find(db, user_id, query, SEARCH_SOURCES, limit=limit)
    except ValueError as error:
        raise BadArguments(str(error)) from error
    lines = []
    for hit in result["hits"]:
        when = f" ({hit['when'][:10]})" if hit.get("when") else ""
        snippet = f": {hit['snippet']}" if hit.get("snippet") else ""
        lines.append(f"- [{hit['source']}] {hit['title']}{when}{snippet}")
    for missing in result["not_searched"]:
        lines.append(f"(not searched: {missing['source']}, {missing['reason']})")
    return "\n".join(lines) or "Nothing found."


_LIMIT = {"type": "integer", "minimum": 1, "description": "How many entries at most."}

TOOLS: tuple[Tool, ...] = (
    Tool(
        name="list_tasks",
        title="Tasks",
        description="The owner's open tasks in Janus, most pressing first, with status and due day.",
        properties={
            "include_done": {"type": "boolean", "description": "Also list finished tasks."},
            "limit": _LIMIT,
        },
        run=_list_tasks,
    ),
    Tool(
        name="search_memory",
        title="Memory",
        description="What Janus remembers about its owner. Without a query, the most recent facts.",
        properties={"query": {"type": "string", "description": "Words to look for."}, "limit": _LIMIT},
        run=_search_memory,
    ),
    Tool(
        name="search",
        title="Search",
        description="Search the owner's stored mail, tasks and topics in Janus. Answers titles with a short excerpt.",
        properties={"query": {"type": "string", "description": "Words to look for."}, "limit": _LIMIT},
        required=("query",),
        run=_search,
    ),
)

BY_NAME = {tool.name: tool for tool in TOOLS}
