"""WebSocket connection registry, one set of sockets per session."""

from __future__ import annotations

import asyncio
import json
from collections import defaultdict

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, session_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[session_id].add(websocket)

    async def disconnect(self, session_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            conns = self._connections.get(session_id)
            if not conns:
                return
            conns.discard(websocket)
            if not conns:
                self._connections.pop(session_id, None)

    async def send(self, websocket: WebSocket, message: dict) -> None:
        try:
            await websocket.send_text(json.dumps(message))
        except Exception:
            # The socket is gone; the receive loop will clean it up.
            pass

    async def broadcast(self, session_id: str, message: dict) -> None:
        async with self._lock:
            targets = list(self._connections.get(session_id, set()))
        if not targets:
            return
        data = json.dumps(message)
        dead: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_text(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.disconnect(session_id, ws)
