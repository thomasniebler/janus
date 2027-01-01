"""What the API says about ready-made automations."""

from typing import Any

from pydantic import BaseModel


class TemplateTool(BaseModel):
    """One toolbox a template uses."""

    id: str
    name: str
    #: Whether unattended runs may use it already; otherwise its review card asks for it.
    allowed: bool


class AutomationTemplate(BaseModel):
    """One ready-made automation the user can start from."""

    id: str
    name: str
    summary: str
    objective: str
    kind: str
    schedule: dict[str, Any] | None = None
    event_type: str | None = None
    tools: list[TemplateTool]
    #: The user's automation made from it, while it waits for review or is approved.
    definition_id: int | None = None
    status: str | None = None


class AutomationTemplateUse(BaseModel):
    """Start from a template."""

    #: The browser's timezone, for the times of a schedule; left out, the owner's clock is used.
    timezone: str | None = None
