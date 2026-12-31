"""Tools of outside services are reported unavailable until the service is connected, so the UI leaves them out."""

from __future__ import annotations

import pytest

from janus import config, main, models, security
from janus.agent_tools import DEFAULT_TOOL_REGISTRY
from janus.services import azure_auth_service, microsoft_auth_service, oauth_connection_service

MICROSOFT_HOST_TOOLS = {
    "microsoft.mail",
    "microsoft.mail.send",
    "microsoft.calendar",
    "microsoft.teams",
    "microsoft.teams.send",
}
OTHER_SERVICE_TOOLS = {
    "jira",
    "whatsapp",
    "whatsapp.send",
    "whatsapp.notify_me",
    "telegram.notify",
    "github",
    "github.issues",
    "linear",
}
ACCOUNT_TOOLS = {"calendar", "calendar.write", "drive", "drive.write"}


@pytest.fixture
def owner(client, db, monkeypatch):
    """A signed-in admin on a server without the instance-wide Microsoft and Azure sign-ins."""
    monkeypatch.setattr(microsoft_auth_service, "is_connected", lambda settings=None: False)
    monkeypatch.setattr(azure_auth_service, "is_enabled", lambda *args: False)
    user = models.User(username="owner", hashed_password="x", is_admin=True)
    db.add(user)
    db.commit()
    main.api.dependency_overrides[security.get_current_user] = lambda: user
    yield user
    main.api.dependency_overrides.pop(security.get_current_user, None)


def _connect(db, user, provider):
    oauth_connection_service.upsert_connection(db, user.id, provider, account_email=None, credentials="{}", scopes=[])
    db.commit()


def _unavailable(client):
    return {tool["id"] for tool in client.get("/api/tools/registry").json()["builtins"] if not tool["available"]}


def test_every_tool_of_an_outside_service_is_unavailable_until_it_is_connected(client, owner):
    """Mail, web search and images are Janus features that stay listed while they are not set up."""
    assert _unavailable(client) == ACCOUNT_TOOLS | MICROSOFT_HOST_TOOLS | OTHER_SERVICE_TOOLS | {"azure.resources"}
    assert {e.id for e in DEFAULT_TOOL_REGISTRY.entries() if e.id.startswith("microsoft.")} == MICROSOFT_HOST_TOOLS


def test_a_google_account_brings_its_tools_even_before_the_extra_permissions(client, db, owner):
    """Drive and calendar changes stay listed as not connected, because the user can allow them."""
    _connect(db, owner, "google")

    assert _unavailable(client) == MICROSOFT_HOST_TOOLS | OTHER_SERVICE_TOOLS | {"azure.resources"}


def test_a_microsoft_account_brings_the_calendar_but_no_google_tool(client, db, owner):
    """A per-user Microsoft account backs the shared calendar tool only."""
    _connect(db, owner, "microsoft")

    assert _unavailable(client) == (
        {"calendar.write", "drive", "drive.write", "azure.resources"} | MICROSOFT_HOST_TOOLS | OTHER_SERVICE_TOOLS
    )


def test_the_host_sign_ins_bring_the_microsoft_tools(client, owner, monkeypatch):
    """The instance-wide sign-ins make the Microsoft 365 and Azure tools available to an admin."""
    monkeypatch.setattr(microsoft_auth_service, "is_connected", lambda settings=None: True)
    monkeypatch.setattr(azure_auth_service, "is_enabled", lambda *args: True)

    assert _unavailable(client) == ACCOUNT_TOOLS | OTHER_SERVICE_TOOLS


def test_connecting_the_other_services_brings_their_tools(client, db, owner):
    """Each service brings its own tools as soon as its account or key is there."""
    db.add_all(
        [
            models.Settings(github_token="x", linear_api_key="x"),
            models.WhatsAppAccount(user_id=owner.id, display_name="Phone", is_enabled=True),
            models.TelegramBot(user_id=owner.id, enabled=True, chat_id="1", encrypted_token="x", bot_username="b"),
            models.PlannerAccount(user_id=owner.id, name="Jira", provider=models.Provider.JIRA, is_active=True),
        ]
    )
    db.commit()

    assert OTHER_SERVICE_TOOLS.isdisjoint(_unavailable(client))


def test_tools_shareable_with_a_peer_say_the_same(client, owner):
    """The picker for another Janus gets the same answer as the Tools page."""
    tools = client.get("/api/a2a/peers/shareable-tools").json()
    missing = {tool["id"] for tool in tools if not tool["available"]}

    assert {"microsoft.mail", "drive"} <= missing
    assert "mail" not in missing


@pytest.mark.parametrize("secret, offered", [("", False), ("secret", True)])
def test_the_login_page_learns_whether_google_sign_in_works(client, monkeypatch, secret, offered):
    """The options are public and offer Google only with a complete client."""
    monkeypatch.setattr(config.settings, "google_client_id", "client")
    monkeypatch.setattr(config.settings, "google_client_secret", secret)

    response = client.get("/api/connections/sign-in-options")

    assert (response.status_code, response.json()) == (200, {"google": offered})
