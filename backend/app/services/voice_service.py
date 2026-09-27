"""Voice hotkey contract — desktop sends transcripts; backend creates tutoring tasks."""

from __future__ import annotations

from app.core.errors import bad_request, not_found
from app.schemas.common import Session, TaskState, utc_now
from app.schemas.ws import WsServerMessageType, server_message
from app.services.task_service import TaskService
from app.storage.sqlite import SqliteStore
from app.ws.manager import ConnectionManager


class VoiceService:
    def __init__(self, store: SqliteStore, tasks: TaskService, ws: ConnectionManager) -> None:
        self._store = store
        self._tasks = tasks
        self._ws = ws

    def _session(self, session_id: str) -> Session:
        session = self._store.get_session(session_id)
        if not session:
            raise not_found("Session", session_id)
        return session

    async def recording_state(self, session_id: str, *, recording: bool) -> dict:
        session = self._session(session_id)
        voice = dict(session.metadata.get("voice") or {})
        voice["recording"] = recording
        voice["updated_at"] = utc_now().isoformat()
        session.metadata["voice"] = voice
        self._store.save_session(session)
        payload = {"recording": recording}
        msg_type = (
            WsServerMessageType.VOICE_RECORDING_STARTED
            if recording
            else WsServerMessageType.VOICE_RECORDING_STOPPED
        )
        await self._ws.broadcast(
            session_id,
            server_message(msg_type, session_id=session_id, payload=payload),
        )
        return payload

    async def submit_transcript(
        self,
        session_id: str,
        *,
        transcript: str,
        is_final: bool,
        auto_start: bool,
    ) -> dict:
        session = self._session(session_id)
        goal = transcript.strip()
        if not goal:
            raise bad_request("Transcript must not be empty")

        voice = dict(session.metadata.get("voice") or {})
        voice["last_transcript"] = goal
        voice["is_final"] = is_final
        voice["updated_at"] = utc_now().isoformat()
        session.metadata["voice"] = voice
        self._store.save_session(session)

        await self._ws.broadcast(
            session_id,
            server_message(
                WsServerMessageType.VOICE_TRANSCRIPT_RECEIVED,
                session_id=session_id,
                payload={"transcript": goal, "is_final": is_final},
            ),
        )

        if not is_final:
            return {"transcript": goal, "is_final": False, "task": None}

        state = await self._tasks.create_task_from_user_request(session_id, goal)
        if auto_start:
            state = await self._tasks.start_task(state.task_id)
        task_goal = state.goal
        await self._ws.broadcast(
            session_id,
            server_message(
                WsServerMessageType.VOICE_TASK_CREATED,
                session_id=session_id,
                task_id=state.task_id,
                payload={
                    "goal": task_goal,
                    "task": state.model_dump(mode="json"),
                    **(
                        {"tutor_response": state.tutor_response}
                        if state.tutor_response
                        else {}
                    ),
                },
            ),
        )
        return {
            "transcript": goal,
            "is_final": True,
            "task_id": state.task_id,
            "task": state,
            **({"tutor_response": state.tutor_response} if state.tutor_response else {}),
        }
