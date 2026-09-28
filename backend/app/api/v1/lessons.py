"""Lesson endpoints.

Only two operations exist: start a lesson, and read its state. There is deliberately
no `verify` or `advance` endpoint — progression is decided by the server from
observations, so exposing those would create a second way to change task state.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.config import get_settings
from app.deps import get_lifecycle
from app.domain.factory import observation_from_payload
from app.schemas.requests import StartLessonRequest
from app.services.lifecycle import LifecycleService, TaskNotFound

router = APIRouter()


@router.post("", status_code=201)
async def start_lesson(
    body: StartLessonRequest,
    lifecycle: LifecycleService = Depends(get_lifecycle),
) -> dict:
    if not lifecycle.session_exists(body.session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    task = await lifecycle.start_lesson(
        body.session_id,
        body.goal,
        observation_from_payload(body.observation),
    )
    return lifecycle.task_state(task.task_id)


@router.get("/{task_id}")
def get_lesson(
    task_id: str,
    lifecycle: LifecycleService = Depends(get_lifecycle),
) -> dict:
    try:
        return lifecycle.task_state(task_id)
    except TaskNotFound:
        raise HTTPException(status_code=404, detail="Lesson not found") from None


@router.get("/{task_id}/diagnostics")
def lesson_diagnostics(
    task_id: str,
    lifecycle: LifecycleService = Depends(get_lifecycle),
) -> dict:
    """Grounding and verification detail. Debug builds only."""
    if not get_settings().debug:
        raise HTTPException(status_code=404, detail="Not found")
    try:
        return lifecycle.diagnostics(task_id)
    except TaskNotFound:
        raise HTTPException(status_code=404, detail="Lesson not found") from None
