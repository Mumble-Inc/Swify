"""In-memory control run store with JSON persistence."""

from __future__ import annotations

import json
import secrets
import threading
from pathlib import Path

from control.completion_gates import enforce_persisted_run_state
from control.models import ControlRun, Mission, MissionEvent, RunSummaryPublic, RunStatus, utc_now

_DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "control_runs.json"
_MAX_MISSION_EVENTS = 120


class ControlStore:
    def __init__(self, path: Path | None = None) -> None:
        self._path = path or _DEFAULT_PATH
        self._lock = threading.Lock()
        self._runs: dict[str, ControlRun] = {}
        self._subscribers: dict[str, list] = {}
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            return
        raw = json.loads(self._path.read_text(encoding="utf-8"))
        for item in raw:
            run = ControlRun.model_validate(item)
            enforce_persisted_run_state(run)
            self._runs[run.run_id] = run

    def _write_payload(self, payload: list[dict]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _snapshot_payload(self) -> list[dict]:
        with self._lock:
            runs = list(self._runs.values())
        # Serialize outside the lock — model_dump can be slow and must not block API handlers.
        return [run.model_dump(mode="json") for run in runs]

    def _persist(self) -> None:
        payload = self._snapshot_payload()
        self._write_payload(payload)

    def new_run_id(self) -> str:
        return f"run-{secrets.token_hex(4)}"

    def create_run(self, goal: str, *, max_concurrent: int, model: str, provider: str) -> ControlRun:
        run_id = self.new_run_id()
        run = ControlRun(
            run_id=run_id,
            goal=goal,
            max_concurrent_agents=max_concurrent,
            model=model,
            provider=provider,
        )
        with self._lock:
            self._runs[run_id] = run
        self._persist()
        return run

    def get(self, run_id: str) -> ControlRun | None:
        with self._lock:
            return self._runs.get(run_id)

    def update(self, run: ControlRun) -> None:
        enforce_persisted_run_state(run)
        with self._lock:
            self._runs[run.run_id] = run
            subs = list(self._subscribers.get(run.run_id, []))
        self._persist()
        for queue in subs:
            queue.put(run)

    def list_summaries(self) -> list[RunSummaryPublic]:
        with self._lock:
            runs = list(self._runs.values())
        out: list[RunSummaryPublic] = []
        for run in sorted(runs, key=lambda r: r.created_at, reverse=True):
            out.append(
                RunSummaryPublic(
                    run_id=run.run_id,
                    goal=run.goal,
                    status=run.status,
                    created_at=run.created_at,
                    ended_at=run.ended_at,
                    mission_count=len(run.missions),
                    running=sum(
                        1
                        for m in run.missions
                        if m.status.value
                        in {"RUNNING", "VERIFYING", "TESTING", "FIXING", "REVIEWING", "STARTING"}
                    ),
                    completed=sum(1 for m in run.missions if m.status.value == "COMPLETED"),
                    failed=sum(1 for m in run.missions if m.status.value == "FAILED"),
                )
            )
        return out

    def subscribe(self, run_id: str):
        import queue

        q: queue.Queue = queue.Queue()
        with self._lock:
            self._subscribers.setdefault(run_id, []).append(q)
        return q

    def unsubscribe(self, run_id: str, q) -> None:
        with self._lock:
            subs = self._subscribers.get(run_id, [])
            if q in subs:
                subs.remove(q)

    def append_mission_event(self, run_id: str, mission_id: str, event: MissionEvent) -> None:
        with self._lock:
            run = self._runs.get(run_id)
            if not run:
                return
            for mission in run.missions:
                if mission.id == mission_id:
                    mission.events.append(event)
                    if len(mission.events) > _MAX_MISSION_EVENTS:
                        mission.events = mission.events[-_MAX_MISSION_EVENTS :]
                    break
            subs = list(self._subscribers.get(run_id, []))
        self._persist()
        if run:
            for queue in subs:
                queue.put(run)
