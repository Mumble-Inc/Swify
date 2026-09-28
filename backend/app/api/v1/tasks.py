from fastapi import APIRouter, Depends, HTTPException

from app.config import get_settings
from app.deps import get_task_service
from app.services.guidance_debug import get_guidance_debug
from app.services.verification_debug import latest_verification, verification_event_log
from app.schemas.common import TaskState, VerificationResult
from app.schemas.requests import (
    CreateTaskRequest,
    IngestEventRequest,
    ScreenObservationRequest,
    VerifyTaskRequest,
)
from app.services.task_service import TaskService

router = APIRouter()


@router.post("", response_model=TaskState, status_code=201)
async def create_task(
    body: CreateTaskRequest,
    service: TaskService = Depends(get_task_service),
) -> TaskState:
    return await service.create_task_from_user_request(body.session_id, body.goal)


@router.get("/{task_id}", response_model=TaskState)
def get_task(
    task_id: str,
    service: TaskService = Depends(get_task_service),
) -> TaskState:
    return service.get_task_state(task_id)


@router.post("/{task_id}/start", response_model=TaskState)
async def start_task(
    task_id: str,
    service: TaskService = Depends(get_task_service),
) -> TaskState:
    return await service.start_task(task_id)


@router.post("/{task_id}/events", response_model=TaskState)
async def ingest_event(
    task_id: str,
    body: IngestEventRequest,
    service: TaskService = Depends(get_task_service),
) -> TaskState:
    return await service.ingest_event(task_id, body.event)


@router.post("/{task_id}/verify", response_model=VerificationResult)
async def verify_task(
    task_id: str,
    body: VerifyTaskRequest,
    service: TaskService = Depends(get_task_service),
) -> VerificationResult:
    return await service.verify_task(task_id, body.verification)


@router.post("/{task_id}/advance", response_model=TaskState)
async def advance_task(
    task_id: str,
    service: TaskService = Depends(get_task_service),
) -> TaskState:
    return await service.advance_task(task_id)


@router.post("/{task_id}/screen", response_model=TaskState)
async def observe_screen(
    task_id: str,
    body: ScreenObservationRequest,
    service: TaskService = Depends(get_task_service),
) -> TaskState:
    return await service.observe_screen(
        task_id,
        body.screen,
        refresh_guide=body.refresh_guide,
    )


@router.get("/{task_id}/diagnostics")
def task_diagnostics(task_id: str) -> dict:
    """Last guidance-build snapshot (``SWIFY_DEBUG=true`` only)."""
    if not get_settings().debug:
        raise HTTPException(status_code=404, detail="Not found")
    payload = get_guidance_debug(task_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="No diagnostics for task")
    payload = dict(payload)
    payload["verification"] = latest_verification(task_id)
    payload["verification_events"] = verification_event_log(task_id)
    return payload
