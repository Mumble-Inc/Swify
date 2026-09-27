"""FastAPI control center for multi-agent ECC/Cursor missions."""

from __future__ import annotations

import json
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from control.controller import CONTROLLER, STORE
from control.models import ControlRun
from ui.runtime_config import RUNTIME

WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"

app = FastAPI(title="Swify Agent Control Center", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:*", "http://localhost:*"],
    allow_origin_regex=r"http://(127\.0\.0\.1|localhost)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class CreateRunRequest(BaseModel):
    goal: str = Field(min_length=1, max_length=8000)
    max_concurrent_agents: int = Field(default=3, ge=1, le=8)
    model: str | None = None
    provider: str = "cursor"


class SettingsUpdate(BaseModel):
    openrouter_model: str | None = None
    cursor_model: str | None = None
    max_concurrent_agents: int | None = None


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "swify-control-center"}


@app.get("/api/settings")
def get_settings() -> dict:
    public = RUNTIME.get_public()
    return {
        **public,
        "cursor_model": public.get("cursor_model") or public.get("openrouter_model"),
        "max_concurrent_agents": public.get("max_concurrent_agents", 3),
        "provider": "cursor",
    }


@app.put("/api/settings")
def update_settings(body: SettingsUpdate) -> dict:
    RUNTIME.update(
        openrouter_model=body.openrouter_model,
        cursor_model=body.cursor_model,
        max_concurrent_agents=body.max_concurrent_agents,
    )
    return get_settings()


@app.get("/api/runs")
def list_runs():
    return [item.model_dump(mode="json") for item in STORE.list_summaries()]


@app.post("/api/runs")
def create_run(body: CreateRunRequest):
    public = RUNTIME.get_public()
    model = body.model or public.get("cursor_model") or public.get("openrouter_model") or ""
    max_c = body.max_concurrent_agents or int(public.get("max_concurrent_agents") or 3)
    run = CONTROLLER.start_run(
        body.goal,
        max_concurrent=max_c,
        model=model,
        provider=body.provider,
    )
    return _run_to_json(run)


@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    run = STORE.get(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return _run_to_json(run)


@app.get("/api/runs/{run_id}/missions/{mission_id}/log")
def mission_log(run_id: str, mission_id: str):
    run = STORE.get(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    mission = next((m for m in run.missions if m.id == mission_id), None)
    if not mission or not mission.log_path:
        raise HTTPException(status_code=404, detail="Log not found")
    path = Path(mission.log_path)
    if not path.exists():
        return {"lines": []}
    text = path.read_text(encoding="utf-8", errors="replace")
    return {"lines": text.splitlines()[-500:]}


@app.get("/api/runs/{run_id}/missions/{mission_id}/diff")
def mission_diff(run_id: str, mission_id: str):
    run = STORE.get(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    mission = next((m for m in run.missions if m.id == mission_id), None)
    if not mission or not mission.worktree_path:
        raise HTTPException(status_code=404, detail="Mission worktree not found")
    from worktrees.manager import diff_against_base

    path = Path(mission.worktree_path)
    if not path.exists():
        return {"diff": ""}
    return {"diff": diff_against_base(path)[-200000:]}


@app.get("/api/runs/{run_id}/integration/diff")
def integration_diff(run_id: str):
    run = STORE.get(run_id)
    if not run or not run.integration_worktree:
        raise HTTPException(status_code=404, detail="Integration worktree not found")
    from worktrees.manager import diff_against_base

    path = Path(run.integration_worktree)
    return {"diff": diff_against_base(path)[-200000:] if path.exists() else ""}


@app.get("/api/runs/{run_id}/stream")
def stream_run(run_id: str):
    if not STORE.get(run_id):
        raise HTTPException(status_code=404, detail="Run not found")
    queue = STORE.subscribe(run_id)

    def generator():
        try:
            while True:
                try:
                    run = queue.get(timeout=1.0)
                except Exception:
                    yield ": keepalive\n\n"
                    continue
                payload = _run_to_stream_json(run)
                yield f"data: {json.dumps(payload, default=str)}\n\n"
                if run.status.value in {"COMPLETED", "FAILED", "CANCELLED"}:
                    time.sleep(0.3)
                    if queue.empty():
                        break
        finally:
            STORE.unsubscribe(run_id, queue)

    return StreamingResponse(generator(), media_type="text/event-stream")


def _run_to_json(run: ControlRun) -> dict:
    return run.model_dump(mode="json")


def _run_to_stream_json(run: ControlRun) -> dict:
    """Smaller SSE payloads so the API stays responsive under agent event churn."""
    data = run.model_dump(mode="json")
    for mission in data.get("missions", []):
        events = mission.get("events") or []
        if len(events) > 40:
            mission["events"] = events[-40:]
    return data


def _mount_static(app: FastAPI) -> None:
    if not WEB_DIST.exists():
        return
    assets = WEB_DIST / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404)
        index = WEB_DIST / "index.html"
        if index.exists():
            return FileResponse(index)
        raise HTTPException(status_code=404)


_mount_static(app)
