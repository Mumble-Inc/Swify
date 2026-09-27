"""WebSocket connection registry per session."""

from __future__ import annotations

import asyncio
from collections import defaultdict

from fastapi import WebSocket

from app.schemas.ws import WsEnvelope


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

    async def broadcast(self, session_id: str, message: WsEnvelope) -> None:
        async with self._lock:
            targets = list(self._connections.get(session_id, set()))
        if not targets:
            return
        data = message.model_dump_json()
        dead: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_text(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.disconnect(session_id, ws)
