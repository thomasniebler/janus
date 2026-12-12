"""Category settings: a toolbox's own setting beats its category's, which beats the mode and the default."""

from types import SimpleNamespace

import pytest

from janus import models, security, tool_catalog, tool_category_policy, tool_policy
from janus.agent_tools import DEFAULT_TOOL_REGISTRY
from janus.main import api
from janus.tool_registry import ToolRegistryEntry


def _user(db, username="category-owner") -> models.User:
    user = models.User(username=username, hashed_password="x", is_admin=False)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _entry(tool_id: str) -> ToolRegistryEntry:
    return next(entry for entry in DEFAULT_TOOL_REGISTRY.entries() if entry.id == tool_id)


def _confirmed(db, user, *, entries=None):
    entry_list = list(entries or DEFAULT_TOOL_REGISTRY.entries())
    return tool_policy.unattended_tool_sets(db, user.id, entry_list, task_mode="trigger")[1]


def test_scope_is_read_for_read_only_toolboxes_and_write_for_the_rest():
    """Mixed and admin toolboxes count as writing: they can change or send something."""
    assert tool_policy.scope_of(_entry("mail")) == "read"
    assert tool_policy.scope_of(_entry("mail.send")) == "write"
    assert tool_policy.scope_of(_entry("memory")) == "write"  # mixed
    assert tool_policy.scope_of(_entry("shell")) == "write"  # admin


def test_a_category_setting_applies_to_its_class_only(db):
    """Turning off Messaging's writing toolboxes leaves its reading ones and other categories alone."""
    user = _user(db)
    tool_category_policy.update_category_policy(db, user.id, "messaging", "write", unattended_allowed=False)

    confirmed = _confirmed(db, user)

    assert "mail" in confirmed and "whatsapp" in confirmed  # reading, untouched
    assert "mail.label" not in confirmed and "whatsapp.notify_me" not in confirmed  # writing, now off
    assert "memory" in confirmed  # another category


def test_a_category_can_allow_its_writes_that_default_to_off(db):
    """Allowing Messaging's writes allows Send mail without a toolbox row of its own."""
    user = _user(db)
    assert "mail.send" not in _confirmed(db, user)

    tool_category_policy.update_category_policy(db, user.id, "messaging", "write", unattended_allowed=True)

    assert {"mail.send", "whatsapp.send", "microsoft.mail.send"} <= _confirmed(db, user)
    rows = {row["tool_id"]: row for row in tool_policy.describe_policies(db, user.id, DEFAULT_TOOL_REGISTRY.entries())}
    assert rows["mail.send"]["unattended_allowed"] is True
    assert rows["mail.send"]["unattended_source"] == "category"
    assert rows["mail.send"]["overridden"] is False


def test_the_toolbox_own_setting_beats_its_category(db):
    """The mailbox's own switch wins over Messaging's: no sending by default, except this mailbox."""
    user = _user(db)
    tool_category_policy.update_category_policy(db, user.id, "messaging", "write", unattended_allowed=False)
    tool_policy.set_policy(db, user.id, "mail.label", True)

    confirmed = _confirmed(db, user)

    assert "mail.label" in confirmed and "whatsapp.notify_me" not in confirmed
    rows = {row["tool_id"]: row for row in tool_policy.describe_policies(db, user.id, DEFAULT_TOOL_REGISTRY.entries())}
    assert rows["mail.label"]["unattended_source"] == "tool"
    # Reset returns to the category's value, not the registry default.
    assert rows["whatsapp.notify_me"]["default_unattended_allowed"] is False
    assert rows["whatsapp.notify_me"]["unattended_source"] == "category"


def test_a_category_setting_beats_allow_everything_and_the_mode_fills_the_rest(db):
    """Under Allow everything a category's Off stays off while unset categories are allowed."""
    user = _user(db)
    tool_category_policy.update_category_policy(db, user.id, "messaging", "write", unattended_allowed=False)
    tool_policy.set_modes(db, user.id, unattended_mode="allow_all")

    confirmed = _confirmed(db, user)

    assert "mail.send" not in confirmed and "whatsapp.send" not in confirmed
    assert {"github", "linear", "shell"} <= confirmed
    rows = {row["tool_id"]: row for row in tool_policy.describe_policies(db, user.id, DEFAULT_TOOL_REGISTRY.entries())}
    assert rows["github"]["unattended_allowed"] is False  # the shown switch ignores the mode
    assert rows["github"]["effective_unattended_allowed"] is True


def test_a_category_setting_never_lifts_a_lock_or_a_feature_switch(db):
    """Locked and switch-governed toolboxes ignore the category, even when it says Allowed."""
    user = _user(db)
    for category in ("automation", "janus"):
        tool_category_policy.update_category_policy(db, user.id, category, "write", unattended_allowed=True)

    offered, confirmed = tool_policy.unattended_tool_sets(
        db, user.id, list(DEFAULT_TOOL_REGISTRY.entries()), task_mode="trigger"
    )

    for locked in ("triggers.propose", "character.propose", "ui_actions", "images"):
        assert locked not in offered
    assert "self_evolution" not in confirmed
    assert "delegation" in confirmed  # an ordinary write toolbox of the category is allowed


def test_entries_outside_the_catalog_have_no_category_layer(db):
    """A remote MCP tool is placed nowhere, so no category setting reaches it."""
    user = _user(db)
    remote = ToolRegistryEntry(
        id="mcp.1.search",
        display_name="Remote",
        description="remote",
        required_capabilities=("mcp",),
        operation="mixed",
        risk_level="high",
        confirmation="required",
        docs_ref=None,
        builder=lambda context: [],
    )
    for category in tool_catalog.CATEGORIES:
        tool_category_policy.update_category_policy(
            db, user.id, category.id, "write", unattended_allowed=True, chat_mode="always"
        )

    assert "mcp.1.search" not in tool_policy.unattended_allowed_tool_ids(db, user.id, [remote])
    assert "mcp.1.search" not in tool_policy.chat_preconfirmed_tool_ids(db, user.id, [remote])


def test_in_chat_category_values_and_precedence(db):
    """Off in chat withholds a category's asking tools; an own Ask beats a category's Always allow."""
    user = _user(db)
    entries = DEFAULT_TOOL_REGISTRY.entries()
    tool_category_policy.update_category_policy(db, user.id, "messaging", "write", chat_mode="off")
    withheld = tool_policy.chat_withheld_tool_ids(db, user.id, entries)
    assert {"mail.send", "whatsapp.send"} <= withheld and "github" not in withheld

    tool_category_policy.update_category_policy(db, user.id, "messaging", "write", chat_mode="always")
    tool_policy.update_policy(db, user.id, "whatsapp.send", chat_mode="ask", entry=_entry("whatsapp.send"))
    preconfirmed = tool_policy.chat_preconfirmed_tool_ids(db, user.id, entries)
    assert "mail.send" in preconfirmed and "whatsapp.send" not in preconfirmed
    assert not tool_policy.chat_withheld_tool_ids(db, user.id, entries) & {"mail.send", "whatsapp.send"}

    rows = {row["tool_id"]: row for row in tool_policy.describe_policies(db, user.id, entries)}
    assert (rows["mail.send"]["chat_mode"], rows["mail.send"]["chat_source"]) == ("always", "category")
    assert (rows["whatsapp.send"]["chat_mode"], rows["whatsapp.send"]["chat_source"]) == ("ask", "tool")


def test_an_in_chat_category_value_reaches_only_tools_that_ask_in_chat(db):
    """Off in chat on Messaging's reading class leaves tools without an In chat switch running in chat."""
    user = _user(db)
    entries = DEFAULT_TOOL_REGISTRY.entries()
    for scope in ("read", "write"):
        tool_category_policy.update_category_policy(db, user.id, "messaging", scope, chat_mode="off")

    rows = {row["tool_id"]: row for row in tool_policy.describe_policies(db, user.id, entries)}

    assert (rows["mail"]["chat_mode"], rows["mail"]["default_chat_mode"]) == ("allowed", "allowed")
    assert (rows["mail.label"]["chat_mode"], rows["mail.label"]["chat_source"]) == ("allowed", "default")
    assert rows["mail.send"]["chat_mode"] == "off"
    withheld = tool_policy.chat_withheld_tool_ids(db, user.id, entries)
    assert "mail.send" in withheld and "mail" not in withheld and "mail.label" not in withheld
    assert {"mail", "mail.label"} <= tool_policy.chat_preconfirmed_tool_ids(db, user.id, entries)


def test_in_chat_allow_all_yields_to_a_category_that_still_asks(db):
    """A category set to Ask every time keeps asking under the In chat: Allow all mode."""
    user = _user(db)
    tool_category_policy.update_category_policy(db, user.id, "messaging", "write", chat_mode="ask")
    tool_policy.set_modes(db, user.id, chat_mode="allow_all")

    preconfirmed = tool_policy.chat_preconfirmed_tool_ids(db, user.id, DEFAULT_TOOL_REGISTRY.entries())

    assert "mail.send" not in preconfirmed and "github" in preconfirmed


def test_category_settings_belong_to_one_user_and_clearing_deletes_the_row(db):
    """Another user's settings never apply; clearing both values removes the row."""
    owner, other = _user(db, "owner"), _user(db, "other")
    tool_category_policy.update_category_policy(db, owner.id, "messaging", "write", unattended_allowed=True)

    assert "mail.send" in _confirmed(db, owner)
    assert "mail.send" not in _confirmed(db, other)

    tool_category_policy.update_category_policy(db, owner.id, "messaging", "write", unattended_allowed=None)
    assert db.query(models.ToolCategoryPolicy).count() == 0


def test_update_category_policy_rejects_unknown_input(db):
    """An unknown category, scope or In chat value is refused before anything is written."""
    user = _user(db)
    with pytest.raises(tool_policy.CategoryError):
        tool_category_policy.update_category_policy(db, user.id, "nope", "write", unattended_allowed=True)
    with pytest.raises(tool_policy.CategoryError):
        tool_category_policy.update_category_policy(db, user.id, "messaging", "admin", unattended_allowed=True)
    with pytest.raises(tool_policy.ChatSwitchError):
        tool_category_policy.update_category_policy(db, user.id, "messaging", "write", chat_mode="maybe")
    assert db.query(models.ToolCategoryPolicy).count() == 0


def test_category_policy_api_round_trips_and_the_registry_reports_it(client, db):
    """PUT sets and clears a scope; the registry lists every category with its stored read and write values."""
    user = _user(db)
    api.dependency_overrides[security.get_current_user] = lambda: SimpleNamespace(id=user.id, is_admin=False)
    try:
        before = client.get("/api/tools/registry").json()["categories"]
        assert before[0]["id"] == "messaging"
        assert before[0]["write"] == {"unattended_allowed": None, "chat_mode": None}

        updated = client.put(
            "/api/tools/category-policies/messaging/write", json={"unattended_allowed": True, "chat_mode": "off"}
        )
        assert updated.status_code == 200
        assert updated.json()["write"] == {"unattended_allowed": True, "chat_mode": "off"}
        assert updated.json()["read"] == {"unattended_allowed": None, "chat_mode": None}
        registry = client.get("/api/tools/registry").json()
        assert registry["categories"][0]["write"]["unattended_allowed"] is True
        send = next(entry for entry in registry["builtins"] if entry["id"] == "mail.send")
        assert (send["unattended_allowed"], send["unattended_source"], send["chat_mode"]) == (True, "category", "off")

        # Only the sent field changes; null clears.
        client.put("/api/tools/category-policies/messaging/write", json={"chat_mode": None})
        assert client.get("/api/tools/registry").json()["categories"][0]["write"] == {
            "unattended_allowed": True,
            "chat_mode": None,
        }

        assert (
            client.put("/api/tools/category-policies/nope/write", json={"unattended_allowed": True}).status_code == 404
        )
        assert client.put("/api/tools/category-policies/messaging/admin", json={}).status_code == 404
        assert (
            client.put("/api/tools/category-policies/messaging/write", json={"chat_mode": "allowed"}).status_code == 422
        )
    finally:
        api.dependency_overrides.pop(security.get_current_user, None)
