"""GitHub tools for agent execution: pull requests (``github``) and filing issues (``github.issues``).

Issues are an entry of their own, so *Always allow* on an issue's approval card
never also allows merging pull requests.
"""

from __future__ import annotations

import re
from typing import Any

from langchain_core.tools import BaseTool, tool
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.agent_toolboxes.shared import ToolContext
from janus.services.github_service import GitHubService
from janus.tool_registry import ToolRegistryEntry

TITLE_MIN_CHARS = 5
#: GitHub's own limit.
TITLE_MAX_CHARS = 256
BODY_MIN_CHARS = 40
BODY_MAX_CHARS = 20_000
#: ``owner/name``. The value becomes part of the API path, so nothing else may pass.
_REPO_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/(?!\.{1,2}$)[A-Za-z0-9._-]+")


def _load_github_service(context: ToolContext) -> tuple[GitHubService, str | None]:
    """Return a configured GitHub service and default repository."""
    settings = context.db.query(models.Settings).first()
    if settings is None or not settings.github_token:
        raise ValueError("GitHub token is not configured. Add it in Settings → Connections → Developer.")
    token = security.security_service.decrypt(settings.github_token)
    return GitHubService(token=token), settings.github_default_repo


def build_github_tools(context: ToolContext) -> list[BaseTool]:
    """Build GitHub PR management tools."""

    @tool("list_prs")
    def list_prs(repo: str | None = None, state: str = "open", limit: int = 20) -> list[dict[str, Any]]:
        """Lists pull requests for the configured GitHub repository."""
        service, default_repo = _load_github_service(context)
        try:
            resolved_repo = repo or default_repo
            if not resolved_repo:
                raise ValueError("No repository specified and no default repository is configured.")
            return service.list_pull_requests(repo=resolved_repo, state=state, limit=limit)
        finally:
            service.close()

    @tool("merge_pr")
    def merge_pr(pull_number: int, repo: str | None = None, merge_method: str = "squash") -> dict[str, Any]:
        """Merges a GitHub pull request."""
        service, default_repo = _load_github_service(context)
        try:
            resolved_repo = repo or default_repo
            if not resolved_repo:
                raise ValueError("No repository specified and no default repository is configured.")
            return service.merge_pull_request(
                repo=resolved_repo,
                pull_number=pull_number,
                merge_method=merge_method,
            )
        finally:
            service.close()

    return [list_prs, merge_pr]


def _default_repo(db: Session) -> str | None:
    """Return the configured default repository without calling GitHub."""
    settings = db.query(models.Settings).first()
    return (settings.github_default_repo or "").strip() or None if settings else None


def _issue_problem(repo: str | None, title: str, body: str) -> str | None:
    """Return why an issue cannot be filed as given, if it cannot."""
    if not repo:
        return "No repository was named and no default repository is configured. Ask the user which one to use."
    if not _REPO_RE.fullmatch(repo):
        return "repo must be written as owner/name."
    if "\n" in title or "\r" in title or not TITLE_MIN_CHARS <= len(title) <= TITLE_MAX_CHARS:
        return f"The title must be one line of {TITLE_MIN_CHARS} to {TITLE_MAX_CHARS} characters."
    if not BODY_MIN_CHARS <= len(body) <= BODY_MAX_CHARS:
        return f"The body must be {BODY_MIN_CHARS} to {BODY_MAX_CHARS} characters of Markdown (got {len(body)})."
    return None


def _file_issue(service: GitHubService, repo: str, title: str, body: str) -> Any:
    """Create the issue unless an open one already has its title."""
    try:
        wanted = title.casefold()
        for issue in service.list_open_issues(repo=repo):
            if str(issue["title"] or "").strip().casefold() == wanted:
                return (
                    f"REFUSED: open issue #{issue['number']} already has this title: {issue['url']}. "
                    "Nothing was created. Give the user that link."
                )
        return service.create_issue(repo=repo, title=title, body=body)
    except ValueError as error:
        raise ValueError(
            f"GitHub did not confirm the issue in {repo}: {error} If access was refused or the repository was not "
            "found, the token under Settings → Connections → Developer needs access to that repository with "
            "Issues: Read and write."
        ) from error


def build_github_issue_tools(context: ToolContext) -> list[BaseTool]:
    """Build the tool that files GitHub issues."""

    @tool("create_github_issue")
    def create_github_issue(title: str, body: str, repo: str | None = None) -> Any:
        """Creates a GitHub issue and returns its number and link; give the user the link.

        Call it as soon as the user asks for an issue: they check the full text on the approval card, so do not
        ask for a confirmation first.
        title: one line of 5-256 characters naming the change or the bug.
        body: Markdown, 40-20000 characters, that someone can act on without asking: the context and why it
        matters, what should change, and how to tell it is done. A text the user wrote for the issue is used as is.
        Anyone can read the issues of a public repository: leave out private details from mail, chats, calendar
        or memory unless the user asked for them to be in it.
        An open issue with the same title is not filed again. A call that breaks a rule answers REFUSED.
        """
        target = (repo or "").strip() or _default_repo(context.db)
        clean_title, clean_body = (title or "").strip(), (body or "").strip()
        problem = _issue_problem(target, clean_title, clean_body)
        if problem or target is None:
            return f"REFUSED: {problem} Nothing was sent to GitHub."
        service, _ = _load_github_service(context)
        try:
            return _file_issue(service, target, clean_title, clean_body)
        finally:
            service.close()

    default_repo = _default_repo(context.db)
    create_github_issue.description += (
        f"\nWithout repo (owner/name), the issue goes to the default repository `{default_repo}`."
        if default_repo
        else "\nNo default repository is configured: pass repo as owner/name, and ask the user if you do not know it."
    )
    return [create_github_issue]


def _issue_approval_note(_user_id: int, _tool_name: str, args: dict[str, Any]) -> str | None:
    """Name the repository on the approval card, also when the call leaves it to the default."""
    repo = str(args.get("repo") or "").strip()
    if not repo:
        db = database.SessionLocal()
        try:
            repo = _default_repo(db) or ""
        finally:
            db.close()
    return f"It goes to {repo}. If that repository is public, anyone can read it." if repo else None


GITHUB_ISSUES_ENTRY = ToolRegistryEntry(
    id="github.issues",
    # Its answer can hold the title and link of an issue someone else wrote.
    reads_untrusted_content=True,
    display_name="Create GitHub issues",
    description="File a new issue (bug report, feature request, task) in a GitHub repository.",
    required_capabilities=("github",),
    operation="write",
    risk_level="medium",
    confirmation="required",
    docs_ref="tools.md#github-issues",
    approval_note=_issue_approval_note,
    builder=lambda context: build_github_issue_tools(context.tool_context),
)
