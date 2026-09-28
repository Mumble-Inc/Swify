from fastapi import APIRouter

from app.api.v1 import lessons, sessions

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(sessions.router, prefix="/sessions", tags=["sessions"])
api_router.include_router(lessons.router, prefix="/lessons", tags=["lessons"])
