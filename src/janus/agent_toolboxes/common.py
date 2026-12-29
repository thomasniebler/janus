"""Always-on Janus agent tools."""

from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool, tool
from sqlalchemy import func, select

from janus import models, time_utils
from janus.agent_toolboxes.shared import ToolContext
from janus.services import drive_service


def build_common_tools(context: ToolContext) -> list[BaseTool]:
    """Build tools that are always available regardless of agent flags."""

    @tool("get_current_datetime")
    def get_current_datetime() -> str:
        """Returns ISO timestamp of current server time."""
        return time_utils.utcnow().isoformat()

    @tool("read_skill")
    def read_skill(name: str) -> dict[str, Any]:
        """Loads one skill's full instructions from the skill library, by the name the skill index shows.

        The system prompt lists each skill with one line; read the skill before you follow it.
        """
        cleaned = " ".join((name or "").split()).strip("* ")
        skill = context.db.scalar(
            select(models.AgentSkill).where(func.lower(models.AgentSkill.name) == cleaned.lower()).limit(1)
        )
        if skill is None:
            names = context.db.scalars(select(models.AgentSkill.name).order_by(models.AgentSkill.name)).all()
            return {"error": f"no skill named {cleaned!r}", "available_skills": [n for n in names if n]}
        return {"name": skill.name, "description": skill.description, "content": skill.content or ""}

    @tool("google_drive_permission")
    def google_drive_permission() -> str:
        """Says what the user must do before Janus can use their Google Drive, Docs and Sheets.

        Use it when the user asks for a file, document or spreadsheet at Google: the permission is still missing.
        """
        return drive_service.NOT_ALLOWED

    tools: list[BaseTool] = [get_current_datetime, read_skill]
    if drive_service.needs_permission(context.db, context.user.id):
        tools.append(google_drive_permission)
    return tools
