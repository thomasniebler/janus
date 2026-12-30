"""The optional Terraform modules in infra/ ask for what the backend really uses."""

import re
from pathlib import Path

import yaml

from janus.services import google_client, google_connect_service, microsoft_connect_service

_INFRA = Path(__file__).resolve().parents[1] / "infra"
#: Google spells these two differently in a sign-in request and on the consent screen.
_LONG_NAMES = {
    "email": "https://www.googleapis.com/auth/userinfo.email",
    "profile": "https://www.googleapis.com/auth/userinfo.profile",
}


def _module(name: str) -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in sorted((_INFRA / "modules" / name).glob("*.tf")))


def test_google_module_lists_every_scope_and_the_callback():
    """A scope missing on the consent screen fails only when a user connects."""
    used = {*google_client.LOGIN_SCOPES, *google_client.CONNECT_SCOPES, google_client.DRIVE_SCOPE}
    module = _module("google")
    listed = set(re.findall(r'"(openid|https://(?:www\.googleapis\.com/auth/|mail\.google\.com/)[^"]*)"', module))
    assert listed == {_LONG_NAMES.get(scope, scope) for scope in used}
    assert f"${{var.base_url}}{google_connect_service.CALLBACK_PATH}" in module


def test_microsoft_module_lists_the_permissions_and_the_callback():
    """Microsoft refuses a sign-in that asks for more than the registration lists."""
    module = _module("microsoft")
    scopes = [
        *microsoft_connect_service.GRAPH_SCOPES,
        microsoft_connect_service.MAIL_SCOPE,
        microsoft_connect_service.MAIL_SEND_SCOPE,
        microsoft_connect_service.TASKS_SCOPE,
    ]
    for scope in scopes:
        assert f'"{scope.rsplit("/", 1)[1]}"' in module
    assert f"${{var.base_url}}{microsoft_connect_service.CALLBACK_PATH}" in module


def test_pulumi_example_uses_the_same_modules():
    """The example has no copy of the setup, and its modules exist."""
    folder = _INFRA / "examples" / "pulumi"
    program = yaml.safe_load((folder / "Pulumi.yaml").read_text(encoding="utf-8"))
    for name, package in program["packages"].items():
        assert (folder / package["parameters"][1] / "main.tf").is_file()
        assert program["resources"][name]["type"] == f"{name}:index:Module"
