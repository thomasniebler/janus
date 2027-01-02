"""FastAPI application factory for the Janus dashboard."""

import asyncio
import os
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

import markdown
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from janus import parked_approvals, security
from janus.api import (
    a2a,
    a2a_peers,
    artifacts,
    auth,
    automation_templates,
    capture,
    character,
    chat_attachments,
    chat_episodes,
    chat_handovers,
    chat_questions,
    coaches,
    connections,
    conversations,
    dashboard,
    desktop,
    dev,
    docs,
    emails,
    errors,
    events,
    first_run,
    github,
    history,
    images,
    inbox,
    knowledge,
    linear,
    llm_models,
    login_codes,
    mcp_server,
    memory,
    planner,
    planner_events,
    planner_items,
    planner_sources,
    planner_suggestions,
    planner_tasks,
    polar,
    push,
    runtime_tasks,
    runtime_triggers,
    search,
    self_evolution,
    skill_suggestions,
    skills,
    speech,
    stats,
    suggestions,
    telegram,
    tool_undos,
    tools,
    topic_notes,
    topics,
    trigger_definitions,
    vacation,
    waiting,
    web_search,
    webhooks,
    whatsapp,
    wiki,
    year_review,
)
from janus.api import status as status_api
from janus.config import settings
from janus.request_origin import TrustedProxyHeadersMiddleware, browser_origins
from janus.resources import frontend_dist_dir
from janus.startup import ensure_runtime_initialized, stop_runtime_trigger_worker
from janus.websocket import telegram_chat, thread_runner
from janus.websocket.briefing import register_briefing_websocket
from janus.websocket.changes import register_changes_websocket
from janus.websocket.chat import register_chat_websocket

frontend_dir = str(frontend_dist_dir())
template_dir = os.path.join(os.path.dirname(__file__), "templates")
templates = Jinja2Templates(directory=template_dir) if os.path.exists(template_dir) else None


#: Threads for blocking work of the event loop: chat tools (also waiting ones) and model helpers.
CHAT_WORKER_THREADS = 64


class RedirectException(Exception):
    """Exception raised to trigger a redirect in FastAPI."""

    def __init__(self, url: str):
        """Initialize the redirect exception."""
        self.url = url


def markdown_filter(text: str) -> str:
    """Convert Markdown text to HTML."""
    if not text:
        return ""
    return markdown.markdown(text, extensions=["extra"])


async def redirect_exception_handler(request: Request, exc: RedirectException):
    """Handle RedirectException by returning a RedirectResponse."""
    return RedirectResponse(url=exc.url, status_code=status.HTTP_303_SEE_OTHER)


async def request_validation_exception_handler(request: Request, exc: RequestValidationError):
    """Answer a 422 like FastAPI does, minus each error's ``input``: it can echo secrets (tokens, passwords) back."""
    errors = [{key: value for key, value in error.items() if key != "input"} for error in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})


async def initialize_first_run_setup() -> None:
    """Upgrade the database, print the first-run setup token if needed, and size the worker pool.

    A chat tool blocks its thread while it waits for approval; the default pool (CPU count + 4) would let
    a few waiting chats hold up all others.
    """
    asyncio.get_running_loop().set_default_executor(
        ThreadPoolExecutor(max_workers=CHAT_WORKER_THREADS, thread_name_prefix="janus-worker")
    )
    telegram_chat.bind_to_running_loop()  # before the workers that deliver Telegram messages start
    threads = thread_runner.bind_to_running_loop()
    ensure_runtime_initialized()
    threads.resume_owed()  # reads `thread_replies`, so only once the database is upgraded
    parked_approvals.recover()


async def shutdown_runtime_workers() -> None:
    """Stop opt-in runtime workers during an orderly application shutdown."""
    stop_runtime_trigger_worker()


def serve_spa(request: Request, fallback: str):
    """Catch-all route to serve the React SPA for any non-API path."""
    if fallback.startswith("api") or fallback.startswith("ws"):
        raise HTTPException(status_code=404)

    safe_path = os.path.normpath(fallback).lstrip(os.sep)
    if ".." in safe_path or safe_path.startswith(os.sep):
        raise HTTPException(status_code=400, detail="Invalid path")

    file_path = os.path.join(frontend_dir, safe_path)
    if os.path.isfile(file_path):
        return FileResponse(file_path)

    index_path = os.path.join(frontend_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)

    return HTMLResponse("Janus Backend is running. Frontend not found. Run 'npm run build' in the frontend directory.")


@asynccontextmanager
async def _lifespan(_api: FastAPI) -> AsyncIterator[None]:
    """Start the runtime with the app and stop its workers with it."""
    await initialize_first_run_setup()
    try:
        yield
    finally:
        await shutdown_runtime_workers()


def create_fastapi_app() -> FastAPI:
    """Create and configure the Janus FastAPI dashboard app."""
    api = FastAPI(
        title="Janus Dashboard",
        lifespan=_lifespan,
        docs_url="/apidocs" if settings.public_api_docs_enabled else None,
        redoc_url="/apiredoc" if settings.public_api_docs_enabled else None,
        openapi_url="/openapi.json" if settings.public_api_docs_enabled else None,
    )

    api.add_middleware(
        CORSMiddleware,
        allow_origins=browser_origins(settings),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    api.add_middleware(TrustedProxyHeadersMiddleware, trusted_proxy_hops=settings.trusted_proxy_hops, settings=settings)

    csrf_dependencies = [Depends(security.enforce_csrf_for_cookie_auth)]

    api.include_router(auth.router, dependencies=csrf_dependencies)
    api.include_router(character.router, dependencies=csrf_dependencies)
    api.include_router(conversations.router, dependencies=csrf_dependencies)
    api.include_router(chat_attachments.router, dependencies=csrf_dependencies)
    api.include_router(chat_episodes.router, dependencies=csrf_dependencies)
    api.include_router(chat_handovers.router, dependencies=csrf_dependencies)
    api.include_router(chat_questions.router, dependencies=csrf_dependencies)
    api.include_router(dashboard.router, dependencies=csrf_dependencies)
    api.include_router(desktop.router, dependencies=csrf_dependencies)
    api.include_router(dev.router, dependencies=csrf_dependencies)
    api.include_router(emails.router, dependencies=csrf_dependencies)
    api.include_router(errors.router, dependencies=csrf_dependencies)
    api.include_router(events.router, dependencies=csrf_dependencies)
    api.include_router(inbox.router, dependencies=csrf_dependencies)
    api.include_router(capture.router, dependencies=csrf_dependencies)
    api.include_router(push.router, dependencies=csrf_dependencies)
    api.include_router(tool_undos.router, dependencies=csrf_dependencies)
    api.include_router(first_run.router, dependencies=csrf_dependencies)
    api.include_router(login_codes.router, dependencies=csrf_dependencies)
    api.include_router(mcp_server.router, dependencies=csrf_dependencies)
    api.include_router(automation_templates.router, dependencies=csrf_dependencies)
    api.include_router(github.router, dependencies=csrf_dependencies)
    api.include_router(images.router, dependencies=csrf_dependencies)
    api.include_router(linear.router, dependencies=csrf_dependencies)
    api.include_router(memory.router, dependencies=csrf_dependencies)
    # Before tools.router: its /api/tools prefix must not shadow /api/tools/a2a-agents.
    api.include_router(a2a.router, dependencies=csrf_dependencies)
    # Its public routes (card, token, JSON-RPC) authenticate by bearer token and send no session cookie.
    api.include_router(a2a_peers.router, dependencies=csrf_dependencies)
    api.include_router(a2a_peers.public_router, dependencies=csrf_dependencies)
    api.include_router(tools.router, dependencies=csrf_dependencies)
    api.include_router(connections.router, dependencies=csrf_dependencies)
    api.include_router(planner_suggestions.router, dependencies=csrf_dependencies)
    api.include_router(planner.router, dependencies=csrf_dependencies)
    api.include_router(planner_sources.router, dependencies=csrf_dependencies)
    api.include_router(planner_items.router, dependencies=csrf_dependencies)
    api.include_router(planner_events.router, dependencies=csrf_dependencies)
    api.include_router(planner_tasks.router, dependencies=csrf_dependencies)
    api.include_router(llm_models.router, dependencies=csrf_dependencies)
    api.include_router(runtime_tasks.router, dependencies=csrf_dependencies)
    api.include_router(runtime_triggers.router, dependencies=csrf_dependencies)
    api.include_router(trigger_definitions.router, dependencies=csrf_dependencies)
    # Before skills.router, whose /api/skills/{skill_id} would otherwise match /api/skills/suggestions.
    api.include_router(skill_suggestions.router, dependencies=csrf_dependencies)
    api.include_router(skills.router, dependencies=csrf_dependencies)
    api.include_router(stats.router, dependencies=csrf_dependencies)
    api.include_router(year_review.router, dependencies=csrf_dependencies)
    api.include_router(topics.router, dependencies=csrf_dependencies)
    api.include_router(topic_notes.router, dependencies=csrf_dependencies)
    api.include_router(artifacts.router, dependencies=csrf_dependencies)
    api.include_router(knowledge.router, dependencies=csrf_dependencies)
    api.include_router(wiki.router, dependencies=csrf_dependencies)
    api.include_router(web_search.router, dependencies=csrf_dependencies)
    api.include_router(self_evolution.router, dependencies=csrf_dependencies)
    api.include_router(whatsapp.router, dependencies=csrf_dependencies)
    api.include_router(telegram.router, dependencies=csrf_dependencies)
    api.include_router(speech.router, dependencies=csrf_dependencies)
    api.include_router(vacation.router, dependencies=csrf_dependencies)
    api.include_router(suggestions.router, dependencies=csrf_dependencies)
    api.include_router(search.router, dependencies=csrf_dependencies)
    api.include_router(waiting.router, dependencies=csrf_dependencies)
    api.include_router(coaches.router, dependencies=csrf_dependencies)
    api.include_router(polar.router, dependencies=csrf_dependencies)
    api.include_router(history.router, dependencies=csrf_dependencies)
    # Its public delivery URL sends no session cookie, so the cookie-only CSRF check never applies to it.
    api.include_router(webhooks.router, dependencies=csrf_dependencies)
    api.include_router(docs.router, dependencies=csrf_dependencies)
    api.include_router(status_api.router, dependencies=csrf_dependencies)

    if os.path.exists(frontend_dir):
        api.mount("/assets", StaticFiles(directory=os.path.join(frontend_dir, "assets")), name="assets")

    api.add_exception_handler(RedirectException, redirect_exception_handler)
    api.add_exception_handler(RequestValidationError, request_validation_exception_handler)
    register_briefing_websocket(api)
    register_chat_websocket(api)
    register_changes_websocket(api)
    api.get("/{fallback:path}")(serve_spa)
    return api


api = create_fastapi_app()
