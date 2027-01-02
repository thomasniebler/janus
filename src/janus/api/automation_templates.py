"""Ready-made automations: the list, and starting from one (web session only)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from janus import automation_templates, database, models, security
from janus import trigger_definition_service as definitions
from janus.agent_tools import DEFAULT_TOOL_REGISTRY
from janus.coaches import setup as coach_setup
from janus.schemas.automation_templates import AutomationTemplate, AutomationTemplateUse
from janus.schemas.runtime_triggers import TriggerDefinitionResponse

router = APIRouter(prefix="/api/runtime/automation-templates", tags=["runtime"])


@router.get("", response_model=list[AutomationTemplate])
def list_automation_templates(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """The templates whose services the owner has connected, with their tools."""
    return automation_templates.available(db, user, DEFAULT_TOOL_REGISTRY)


@router.post("/{template_id}", response_model=TriggerDefinitionResponse, status_code=status.HTTP_201_CREATED)
def use_automation_template(
    template_id: str,
    body: AutomationTemplateUse | None = None,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Save the template as a suggested automation: it runs only after the owner approved it on its card."""
    timezone = (body.timezone if body else None) or coach_setup.owner_timezone(db, user.id)
    try:
        return automation_templates.start(db, user, template_id, DEFAULT_TOOL_REGISTRY, timezone=timezone)
    except automation_templates.UnknownTemplateError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such template.") from error
    except definitions.TriggerDefinitionConflict as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    except definitions.TriggerDefinitionError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
