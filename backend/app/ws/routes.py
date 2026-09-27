"""WebSocket endpoint and client message handling."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from app.deps import get_store, get_task_service, get_ws_manager
from app.schemas.common import UserActionEvent, UserActionType, VerificationRequest
from app.schemas.ws import WsClientMessageType, WsServerMessageType, server_message
from app.services.task_service import TaskService
from app.ws.manager import ConnectionManager

router = APIRouter()


@router.websocket("/ws/{session_id}")
async def session_ws(
    websocket: WebSocket,
    session_id: str,
    ws_manager: ConnectionManager = Depends(get_ws_manager),
    tasks: TaskService = Depends(get_task_service),
) -> None:
    if get_store().get_session(session_id) is None:
        await websocket.close(code=4404)
        return

    await ws_manager.connect(session_id, websocket)
    await ws_manager.broadcast(
        session_id,
        server_message(WsServerMessageType.SESSION_STARTED, session_id=session_id),
    )

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                await ws_manager.broadcast(
                    session_id,
                    server_message(
                        WsServerMessageType.ERROR,
                        session_id=session_id,
                        payload={"message": "Invalid JSON"},
                    ),
                )
                continue

            msg_type = data.get("type")
            task_id = data.get("task_id")
            payload = data.get("payload") or {}

            if msg_type == WsClientMessageType.SCREEN_READY:
                await ws_manager.broadcast(
                    session_id,
                    server_message(
                        WsServerMessageType.SCREEN_READY,
                        session_id=session_id,
                        task_id=task_id,
                        payload={"ready": True},
                    ),
                )
                continue

            if msg_type == WsClientMessageType.OVERLAY_READY:
                await ws_manager.broadcast(
                    session_id,
                    server_message(
                        WsServerMessageType.OVERLAY_READY,
                        session_id=session_id,
                        task_id=task_id,
                        payload={"ready": True},
                    ),
                )
                continue

            if msg_type in {
                WsClientMessageType.VOICE_RECORDING_STARTED,
                WsClientMessageType.VOICE_RECORDING_STOPPED,
            }:
                from app.deps import get_voice_service

                recording = msg_type == WsClientMessageType.VOICE_RECORDING_STARTED
                await get_voice_service().recording_state(session_id, recording=recording)
                continue

            if msg_type == WsClientMessageType.VOICE_TRANSCRIPT:
                from app.deps import get_voice_service

                transcript = str(payload.get("transcript", "")).strip()
                if not transcript:
                    await ws_manager.broadcast(
                        session_id,
                        server_message(
                            WsServerMessageType.ERROR,
                            session_id=session_id,
                            payload={"message": "transcript required"},
                        ),
                    )
                    continue
                await get_voice_service().submit_transcript(
                    session_id,
                    transcript=transcript,
                    is_final=bool(payload.get("is_final", True)),
                    auto_start=bool(payload.get("auto_start", False)),
                )
                continue

            if not task_id:
                await ws_manager.broadcast(
                    session_id,
                    server_message(
                        WsServerMessageType.ERROR,
                        session_id=session_id,
                        payload={"message": "task_id required"},
                    ),
                )
                continue

            if msg_type in {
                WsClientMessageType.USER_ACTION,
                WsClientMessageType.ACTION_COMPLETED,
            }:
                event = UserActionEvent(
                    type=UserActionType(payload.get("action_type", "click")),
                    step_id=payload.get("step_id"),
                    payload=payload,
                )
                await tasks.ingest_event(task_id, event)
                continue

            if msg_type == WsClientMessageType.VERIFICATION_REQUEST:
                step_id = payload.get("step_id")
                if not step_id:
                    await ws_manager.broadcast(
                        session_id,
                        server_message(
                            WsServerMessageType.ERROR,
                            session_id=session_id,
                            task_id=task_id,
                            payload={"message": "step_id required for verification_request"},
                        ),
                    )
                    continue
                request = VerificationRequest(step_id=step_id, context=payload.get("context") or {})
                await tasks.verify_task(task_id, request)
                continue

            await ws_manager.broadcast(
                session_id,
                server_message(
                    WsServerMessageType.ERROR,
                    session_id=session_id,
                    task_id=task_id,
                    payload={"message": f"Unknown message type: {msg_type}"},
                ),
            )
    except WebSocketDisconnect:
        await ws_manager.disconnect(session_id, websocket)
