from fastapi import APIRouter, Depends

from app.deps import get_lifecycle
from app.schemas.requests import SessionResponse
from app.services.lifecycle import LifecycleService

router = APIRouter()


@router.post("", response_model=SessionResponse, status_code=201)
def create_session(
    lifecycle: LifecycleService = Depends(get_lifecycle),
) -> SessionResponse:
    return SessionResponse(id=lifecycle.create_session())
