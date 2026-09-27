from fastapi import APIRouter, Depends

from app.deps import get_session_service
from app.schemas.common import Session
from app.schemas.requests import CreateSessionRequest
from app.services.session_service import SessionService

router = APIRouter()


@router.post("", response_model=Session, status_code=201)
def create_session(
    body: CreateSessionRequest,
    service: SessionService = Depends(get_session_service),
) -> Session:
    return service.create(body.metadata)


@router.get("/{session_id}", response_model=Session)
def get_session(
    session_id: str,
    service: SessionService = Depends(get_session_service),
) -> Session:
    return service.get(session_id)


@router.delete("/{session_id}", status_code=204)
def delete_session(
    session_id: str,
    service: SessionService = Depends(get_session_service),
) -> None:
    service.delete(session_id)
