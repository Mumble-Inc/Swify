"""WebSocket endpoint.

Client → server:
  `observation`      one screen reading (full snapshot or cheap focus poll)
  `cancel`           abandon the active lesson

Server → client:
  `session_started`  connection accepted
  `task_state`       full task snapshot
  `guide`            what to highlight and say for the current step
  `verification`     outcome of one check (`passed` | `pending` | `failed`)
  `step_completed`   a step advanced; a `guide` for the next one follows
  `task_completed`   lesson finished
  `task_failed`      lesson cannot continue, with user-facing copy
  `observation_request`  the backend needs a reading it does not have
  `error`            malformed client message

The client never tells the server that a step is done. It reports observations; the
server decides.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.deps import get_lifecycle, get_ws_manager
from app.domain.factory import observation_from_payload
from app.schemas.requests import ObservationPayload
from app.services.lifecycle import LifecycleService, TaskNotFound
from app.ws.manager import ConnectionManager

logger = logging.getLogger(__name__)

router = APIRouter()

#: Guards against a malformed or hostile client sending unbounded frames.
MAX_MESSAGE_BYTES = 512 * 1024


@router.websocket("/ws/{session_id}")
async def session_ws(
    websocket: WebSocket,
    session_id: str,
    ws_manager: ConnectionManager = Depends(get_ws_manager),
    lifecycle: LifecycleService = Depends(get_lifecycle),
) -> None:
    if not lifecycle.session_exists(session_id):
        # 4404: create the session over REST before connecting.
        await websocket.close(code=4404)
        return

    gate = websocket.app.state.rate_gate
    client = websocket.scope.get("client")
    ip = client[0] if client else "unknown"
    if not gate.allow_ws(str(ip)):
        await websocket.close(code=4429)
        return

    await ws_manager.connect(session_id, websocket)
    await ws_manager.send(
        websocket,
        {"type": "session_started", "session_id": session_id, "payload": {}},
    )

    try:
        while True:
            raw = await websocket.receive_text()
            if len(raw) > MAX_MESSAGE_BYTES:
                await _error(ws_manager, websocket, session_id, "message too large")
                continue

            try:
                message = _decode(raw)
            except ValueError as exc:
                await _error(ws_manager, websocket, session_id, str(exc))
                continue

            kind = message.get("type")
            task_id = message.get("task_id")
            payload = message.get("payload") or {}

            if kind == "observation":
                if not isinstance(task_id, str) or not task_id:
                    await _error(
                        ws_manager, websocket, session_id, "task_id required"
                    )
                    continue
                try:
                    observation = observation_from_payload(
                        ObservationPayload.model_validate(payload)
                    )
                except ValidationError:
                    await _error(
                        ws_manager, websocket, session_id, "invalid observation"
                    )
                    continue
                try:
                    await lifecycle.submit_observation(task_id, observation)
                except TaskNotFound:
                    await _error(ws_manager, websocket, session_id, "unknown task")
                continue

            if kind == "cancel":
                if isinstance(task_id, str) and task_id:
                    try:
                        await lifecycle.cancel(task_id)
                    except TaskNotFound:
                        pass
                continue

            await _error(ws_manager, websocket, session_id, "unknown message type")
    except WebSocketDisconnect:
        pass
    finally:
        await ws_manager.disconnect(session_id, websocket)


def _decode(raw: str) -> dict:
    import json

    try:
        message = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("invalid JSON") from exc
    if not isinstance(message, dict):
        raise ValueError("message must be an object")
    return message


async def _error(
    ws_manager: ConnectionManager,
    websocket: WebSocket,
    session_id: str,
    message: str,
) -> None:
    await ws_manager.send(
        websocket,
        {
            "type": "error",
            "session_id": session_id,
            "payload": {"message": message},
        },
    )
