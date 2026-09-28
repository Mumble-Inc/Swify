"""Swify backend entrypoint."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.api.v1.router import api_router
from app.config import get_settings
from app.http.limits import RateGate
from app.http.middleware import RateLimitMiddleware
from app.ws.routes import router as ws_router


def create_app() -> FastAPI:
    settings = get_settings()
    gate = RateGate(settings)
    app = FastAPI(
        title=settings.app_name,
        version="0.2.0",
        description=(
            "Swify tutoring API. Observations in, guidance out; the server owns "
            "task state and step progression."
        ),
    )
    app.add_middleware(
        CORSMiddleware,
        # Explicit origins, not "*": the webview sends credentials on the WebSocket.
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.state.rate_gate = gate
    app.add_middleware(RateLimitMiddleware, gate=gate)
    app.include_router(health_router)
    app.include_router(api_router)
    app.include_router(ws_router)
    return app


app = create_app()
