"""Janus as an MCP server: the one endpoint an MCP client posts to, opened by a device token of scope ``mcp``."""

from typing import Any

from fastapi import APIRouter, Body, Depends, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from janus import config, database
from janus.request_origin import browser_origin_allowed
from janus.services import mcp_server

router = APIRouter(prefix="/api/mcp", tags=["mcp-server"])


@router.post("", response_model=None)
def mcp_endpoint(
    request: Request,
    message: Any = Body(...),
    db: Session = Depends(database.get_db),
) -> Response:
    """One JSON-RPC request or notification; the answer is a single JSON object (there is no stream).

    A web session is not accepted. A browser page of another origin is refused whatever token it holds.
    """
    origin = request.headers.get("origin")
    if origin is not None and not browser_origin_allowed(origin, config.settings):
        return JSONResponse({"detail": "Invalid Origin header"}, status_code=status.HTTP_403_FORBIDDEN)
    user = mcp_server.caller(db, request.headers.get("authorization"))
    if user is None:
        return JSONResponse(
            {"detail": "Not authenticated"},
            status_code=status.HTTP_401_UNAUTHORIZED,
            headers={"WWW-Authenticate": "Bearer"},
        )
    reply = mcp_server.handle(db, user, message, request.headers)
    if reply.body is None:
        return Response(status_code=reply.status_code)
    return JSONResponse(reply.body, status_code=reply.status_code)


@router.api_route("", methods=["GET", "DELETE"], include_in_schema=False)
def mcp_no_stream_no_session() -> Response:
    """Older clients open a stream with GET and end a session with DELETE; this server has neither."""
    return Response(status_code=status.HTTP_405_METHOD_NOT_ALLOWED, headers={"Allow": "POST"})
