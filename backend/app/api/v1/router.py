from fastapi import APIRouter

from app.api.v1 import sessions, tasks

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(sessions.router, prefix="/sessions", tags=["sessions"])
api_router.include_router(tasks.router, prefix="/tasks", tags=["tasks"])
