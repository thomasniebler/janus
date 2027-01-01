"""The core tools are in every run of the owner: no switch, category or tool list leaves them out."""

from __future__ import annotations

import pytest

from janus import models, tool_policy
from janus import trigger_definition_service as definitions
from janus.agent_task_runner import AgentTaskRun
from janus.agent_toolboxes.common import build_common_tools
from janus.agent_toolboxes.shared import ToolContext
from janus.agent_tools import DEFAULT_TOOL_REGISTRY
from janus.plan_graph import PlanStep, TaskContext
from janus.services import oauth_connection_service as connections
from janus.unattended_execution import execute_unattended_step


@pytest.fixture
def owner(db):
    """An owner whose library holds one skill."""
    user = models.User(username="core-owner", hashed_password="x")
    db.add_all([user, models.AgentSkill(name="Trip", description="Plan a trip", content="Book trains first.")])
    db.commit()
    return user


def _run(db, user, *, mode, requested=(), allowed=None, definition=None, private_context=True):
    """Run one step; return its prompt and what the offered tools are, by name."""
    seen = {}

    def executor(_db, system_prompt, tools, _objective):
        seen.update(prompt=system_prompt, tools={tool.name: tool for tool in tools})
        return AgentTaskRun(output="Done.", tool_calls=())

    execute_unattended_step(
        db,
        user,
        TaskContext(task_id=f"task-{mode}", objective="Plan it", task_mode=mode),
        PlanStep(step_id="step", objective="Plan it", required_tool_ids=requested),
        guidance="",
        task_executor=executor,
        allowed_tool_ids=allowed,
        definition=definition,
        private_context=private_context,
    )
    return seen


def _switch_everything_off(db, user):
    """An old stored switch, and the category that holds the core tools, both off."""
    db.add(models.ToolPolicy(user_id=user.id, tool_id="core", unattended_allowed=False))
    db.add(models.ToolCategoryPolicy(user_id=user.id, category="janus", scope="read", unattended_allowed=False))
    db.add(models.ToolPolicy(user_id=user.id, tool_id="events", unattended_allowed=True))
    db.commit()


@pytest.mark.parametrize("switched_off", [False, True])
def test_every_run_of_the_owner_can_open_a_skill(db, owner, switched_off):
    """An automation without core, a child that names its tools and an ad-hoc run all read the skill they see."""
    if switched_off:
        _switch_everything_off(db, owner)
    automation = definitions.create_definition(
        db, owner.id, name="Plan", objective="Plan it", tool_ids=["memory"], kind="manual"
    )
    runs = [
        _run(db, owner, mode="automation", allowed=frozenset({"memory"}), definition=automation),
        _run(db, owner, mode="delegated", requested=("events",), allowed=frozenset({"events"})),
        _run(db, owner, mode="delegated", allowed=frozenset({"events"})),
        _run(db, owner, mode="trigger", requested=("events",)),
    ]
    for seen in runs:
        assert "**Trip**" in seen["prompt"]
        assert seen["tools"]["read_skill"].invoke({"name": "Trip"})["content"] == "Book trains first."


def test_a_peers_question_gets_the_core_tools_only_when_picked(db, owner):
    """Skills are the owner's text, so another Janus reads them only when the owner allowed that."""
    seen = _run(db, owner, mode="delegated", allowed=frozenset({"events"}), private_context=False)
    assert "read_skill" not in seen["tools"] and "**Trip**" not in seen["prompt"]
    picked = _run(db, owner, mode="delegated", allowed=frozenset({"events", "core"}), private_context=False)
    assert "read_skill" in picked["tools"]


def test_the_core_tools_have_no_switch(db, owner):
    """The settings show them as always on, and a change is refused."""
    _switch_everything_off(db, owner)
    row = next(
        row
        for row in tool_policy.describe_policies(db, owner.id, DEFAULT_TOOL_REGISTRY.entries())
        if row["tool_id"] == "core"
    )
    assert row["always_on"] and row["unattended_allowed"] and not row["overridden"]
    assert row["unattended_source"] == "default" and row["locked_reason"] is None
    for change in (False, True, None):
        with pytest.raises(tool_policy.LockedToolError, match="always included"):
            tool_policy.set_policy(db, owner.id, "core", change)


def test_the_core_tools_stay_minimal(db, owner):
    """Everything in here is in every prompt: the time and the skills, nothing else."""
    connections.upsert_connection(db, owner.id, connections.GOOGLE, account_email=None, credentials="{}", scopes=[])
    db.commit()
    names = [tool.name for tool in build_common_tools(ToolContext(db=db, user=owner))]
    assert names == ["get_current_datetime", "read_skill"]
