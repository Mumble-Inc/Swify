from fastapi import APIRouter

from app.build_info import read_build_id
from app.llm import client as llm
from app.schemas.common import HealthResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        build_id=read_build_id(),
        model_provider=llm.available(),
    )
