"""Let the agent talk about the owner's coaches (``coaches``): read-only.

Reporting a day, undoing a change and starting a coach stay on the Coaches page, where each is one tap.
"""

from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool, tool

from janus.agent_toolboxes.shared import ToolContext
from janus.services import coach_status
from janus.tool_registry import ToolRegistryEntry

COACHES_TOOL_ID = "coaches"


def build_coach_tools(context: ToolContext) -> list[BaseTool]:
    """Build the read-only coach tool for the context's user."""

    @tool("list_coaches")
    def list_coaches() -> dict[str, Any]:
        """List the user's coaches: goal, this week and the next one, the weekly verdicts, and what was shortened.

        A verdict's light is green, yellow, red or unknown, computed by fixed rules; explain it, never change it.
        Do not advise more training than the plan says, and do not diagnose complaints. The user reports a day,
        undoes a change or starts a coach on the Coaches page (/coaches).
        """
        overview = coach_status.get_overview(context.db, context.user.id)
        return {"coaches": [coach.model_dump(mode="json", exclude_none=True) for coach in overview.coaches]}

    return [list_coaches]


COACHES_ENTRY = ToolRegistryEntry(
    id=COACHES_TOOL_ID,
    # The plan's notes come out of a document.
    reads_untrusted_content=True,
    display_name="Read coaches",
    description="Read the user's coaches: their plans, weekly verdicts and changes.",
    required_capabilities=("coaches",),
    operation="read",
    risk_level="low",
    confirmation="never",
    docs_ref="tools.md#read-coaches",
    builder=lambda context: build_coach_tools(context.tool_context),
)
