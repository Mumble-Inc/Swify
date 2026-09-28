from fastapi import APIRouter

from app.llm import client as llm
from app.schemas.common import HealthResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(model_provider=llm.available())
