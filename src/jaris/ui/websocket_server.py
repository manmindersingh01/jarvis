"""WebSocket server for JARIS desktop UI communication.

Broadcasts state changes, transcriptions, and responses to all
connected Electron/browser clients on port 8765.
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime
from typing import Any

import websockets
from websockets.server import WebSocketServerProtocol

logger = logging.getLogger(__name__)

_clients: set[WebSocketServerProtocol] = set()
_server: Any = None


async def _handler(ws: WebSocketServerProtocol) -> None:
    """Handle a new WebSocket client connection."""
    _clients.add(ws)
    logger.info(f"UI client connected ({len(_clients)} total)")

    # Send a greeting with current time info
    now = datetime.now()
    hour = now.hour
    if hour < 12:
        time_of_day = "morning"
    elif hour < 17:
        time_of_day = "afternoon"
    else:
        time_of_day = "evening"

    greeting = {
        "type": "greeting",
        "time_of_day": time_of_day,
        "time": now.strftime("%-I:%M %p"),
        "day": now.strftime("%A"),
    }
    try:
        await ws.send(json.dumps(greeting))
    except websockets.ConnectionClosed:
        pass

    try:
        async for _msg in ws:
            # We don't expect messages from the UI for now,
            # but keep the connection alive by reading.
            pass
    except websockets.ConnectionClosed:
        pass
    finally:
        _clients.discard(ws)
        logger.info(f"UI client disconnected ({len(_clients)} total)")


async def broadcast(message: dict) -> None:
    """Send a JSON message to all connected UI clients."""
    if not _clients:
        return

    payload = json.dumps(message)
    # Send to all clients, remove any that have disconnected
    disconnected = set()
    for ws in _clients:
        try:
            await ws.send(payload)
        except websockets.ConnectionClosed:
            disconnected.add(ws)

    _clients.difference_update(disconnected)


async def broadcast_state(state: str) -> None:
    """Broadcast a state change to all UI clients."""
    await broadcast({"type": "state", "state": state})


async def broadcast_user_text(text: str) -> None:
    """Broadcast user's transcribed speech."""
    await broadcast({"type": "user_text", "text": text})


async def broadcast_jaris_text(text: str) -> None:
    """Broadcast JARIS's response text."""
    await broadcast({"type": "jaris_text", "text": text})


async def start_server(host: str = "localhost", port: int = 8765) -> None:
    """Start the WebSocket server in the background."""
    global _server
    try:
        _server = await websockets.serve(_handler, host, port)
        logger.info(f"UI WebSocket server running on ws://{host}:{port}")
    except OSError as e:
        logger.warning(f"Could not start UI WebSocket server: {e}")
        logger.warning("Desktop UI will not be available this session.")


async def stop_server() -> None:
    """Stop the WebSocket server."""
    global _server
    if _server is not None:
        _server.close()
        await _server.wait_closed()
        _server = None
        logger.info("UI WebSocket server stopped")
