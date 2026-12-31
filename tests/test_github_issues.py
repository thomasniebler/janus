"""Tests for filing GitHub issues from chat (``github.issues``)."""

from __future__ import annotations

import json

import httpx
import pytest

from janus import models, security, tool_catalog
from janus.agent_toolboxes import github as github_toolbox
from janus.agent_toolboxes.shared import ToolContext
from janus.agent_tools import DEFAULT_TOOL_REGISTRY
from janus.runtime_adapter import TASK_MODE_ALLOWED_TOOL_IDS
from janus.services.github_service import GitHubService

BODY = "Groups cannot have marker keywords, so mails never land in them. Add them."


@pytest.fixture
def user(db):
    """A user of an instance with a GitHub token and a default repository."""
    user = models.User(username="reporter", hashed_password="x")
    token = security.security_service.encrypt("ghp_test")
    db.add_all([user, models.Settings(github_token=token, github_default_repo="acme/app")])
    db.commit()
    return user


@pytest.fixture
def github(monkeypatch):
    """A fake GitHub API: ``open`` are the open issues, ``requests`` what was asked of it."""

    class Fake:
        def __init__(self) -> None:
            self.open: list[dict] = []
            self.requests: list[httpx.Request] = []
            self.status = 201

        def handle(self, request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            if request.method == "GET":
                return httpx.Response(200, json=self.open)
            if self.status >= 400:
                return httpx.Response(self.status, json={"message": "Resource not accessible by personal access token"})
            title = json.loads(request.content)["title"]
            return httpx.Response(201, json={"number": 7, "title": title, "html_url": "https://github.com/x/issues/7"})

        def created(self) -> list[tuple[str, dict]]:
            return [(r.url.path, json.loads(r.content)) for r in self.requests if r.method == "POST"]

    fake = Fake()
    monkeypatch.setattr(
        github_toolbox,
        "GitHubService",
        lambda token: GitHubService(token, transport=httpx.MockTransport(fake.handle)),
    )
    return fake


def _tool(db, user):
    (tool,) = github_toolbox.build_github_issue_tools(ToolContext(db=db, user=user))
    return tool


def test_files_an_issue_in_the_default_repository(db, user, github):
    """Without a repository the issue goes to the default one, and the answer carries its link."""
    tool = _tool(db, user)
    assert "`acme/app`" in tool.description

    answer = tool.invoke({"title": " Markers for groups ", "body": BODY})

    assert github.created() == [("/repos/acme/app/issues", {"title": "Markers for groups", "body": BODY})]
    assert answer == {
        "number": 7,
        "title": "Markers for groups",
        "url": "https://github.com/x/issues/7",
        "repo": "acme/app",
    }


def test_a_named_repository_wins_over_the_default(db, user, github):
    """An explicit owner/name is used instead of the default repository."""
    _tool(db, user).invoke({"title": "Markers for groups", "body": BODY, "repo": "acme/other.app"})

    assert [path for path, _ in github.created()] == ["/repos/acme/other.app/issues"]


def test_an_open_issue_with_the_same_title_is_not_filed_again(db, user, github):
    """The same title answers with the open issue; a pull request of that title does not count."""
    pull = {"number": 1, "title": "Other title", "html_url": "https://github.com/x/pull/1", "pull_request": {}}
    github.open = [{"number": 3, "title": "markers FOR groups", "html_url": "https://github.com/x/issues/3"}, pull]
    tool = _tool(db, user)

    answer = tool.invoke({"title": "Markers for groups", "body": BODY})
    assert answer.startswith("REFUSED") and "https://github.com/x/issues/3" in answer
    assert github.created() == []

    tool.invoke({"title": "Other title", "body": BODY})
    assert len(github.created()) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"repo": "../../user"},
        {"repo": "acme/.."},
        {"repo": "acme/app/../../other"},
        {"repo": "acme/app?x=1"},
        {"repo": "https://github.com/acme/app"},
        {"title": "Two\nlines"},
        {"title": "x"},
        {"title": "x" * 257},
        {"body": "too short"},
        {"body": "x" * 20_001},
    ],
)
def test_bad_input_never_reaches_github(db, user, github, changes):
    """A malformed repository, title or body is refused before any request."""
    answer = _tool(db, user).invoke({"title": "Markers for groups", "body": BODY, **changes})

    assert answer.startswith("REFUSED") and "Nothing was sent to GitHub" in answer
    assert github.requests == []


def test_without_any_repository_janus_is_told_to_ask(db, user, github):
    """No default repository and none named: refused with the question to ask."""
    db.query(models.Settings).first().github_default_repo = None
    db.commit()
    tool = _tool(db, user)

    assert "No default repository" in tool.description
    assert "Ask the user which one" in tool.invoke({"title": "Markers for groups", "body": BODY})
    assert github.requests == []


def test_a_token_without_issue_access_says_what_is_missing(db, user, github):
    """GitHub's refusal comes back with the permission the token needs."""
    github.status = 403

    with pytest.raises(ValueError, match="not accessible.*Issues: Read and write"):
        _tool(db, user).invoke({"title": "Markers for groups", "body": BODY})


def test_the_approval_card_names_the_repository(db, user, monkeypatch):
    """The card says where the issue goes, also when the call leaves it to the default."""
    monkeypatch.setattr(github_toolbox.database, "SessionLocal", lambda: db)
    note = github_toolbox.GITHUB_ISSUES_ENTRY.approval_note

    assert "acme/other" in note(user.id, "create_github_issue", {"repo": "acme/other"})
    assert "acme/app" in note(user.id, "create_github_issue", {"repo": None})
    db.query(models.Settings).first().github_default_repo = None
    db.commit()
    assert note(user.id, "create_github_issue", {}) is None


def test_issues_are_a_chat_entry_of_their_own(db, user):
    """Allowing issues for good must not allow merging pull requests."""
    entries = {entry.id: entry for entry in DEFAULT_TOOL_REGISTRY.entries()}

    assert entries["github.issues"].confirmation == "required"
    assert "github.issues" in TASK_MODE_ALLOWED_TOOL_IDS["chat"]
    merge_tools = {tool.name for tool in github_toolbox.build_github_tools(ToolContext(db=db, user=user))}
    assert merge_tools == {"list_prs", "merge_pr"}
    assert tool_catalog.placement_for("github", "").service == tool_catalog.placement_for("github.issues", "").service
