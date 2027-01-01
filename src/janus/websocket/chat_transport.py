"""What a chat session needs of a client: text frames in, text frames out.

A browser's WebSocket is one such client (:class:`WebSocketTransport`); a thread that answers without a
browser and the linked Telegram chat are others, with transports of their own. The session
(:func:`janus.websocket.chat.serve_chat`) and :class:`~janus.websocket.chat_inbox.ChatInbox` know only
this protocol.

A transport says that its client is gone by raising ``WebSocketDisconnect`` from ``receive_text`` or
``send_text``: the one exception the session already treats as the ordinary end of a connection.
"""

from __future__ import annotations

from typing import Protocol

from fastapi import WebSocket, status
from starlette.websockets import WebSocketState


class ChatTransport(Protocol):
    """One client of a chat session."""

    @property
    def is_open(self) -> bool:
        """Whether a frame can still go out."""

    async def receive_text(self) -> str:
        """The client's next frame; ``WebSocketDisconnect`` once it left."""

    async def send_text(self, frame: str) -> None:
        """Hand one frame to the client."""

    async def close(self, code: int = status.WS_1000_NORMAL_CLOSURE) -> None:
        """End the connection from the session's side."""


class WebSocketTransport:
    """A browser or app on a WebSocket."""

    def __init__(self, websocket: WebSocket) -> None:
        """Serve ``websocket``, which is already accepted."""
        self._websocket = websocket

    @property
    def is_open(self) -> bool:
        """Whether both sides are still connected."""
        connected = WebSocketState.CONNECTED
        return self._websocket.client_state == connected and self._websocket.application_state == connected

    async def receive_text(self) -> str:
        """The next frame of the socket."""
        return await self._websocket.receive_text()

    async def send_text(self, frame: str) -> None:
        """Send one frame."""
        await self._websocket.send_text(frame)

    async def close(self, code: int = status.WS_1000_NORMAL_CLOSURE) -> None:
        """Close the socket."""
        await self._websocket.close(code=code)
