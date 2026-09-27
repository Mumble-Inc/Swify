"""Swify multi-agent control plane."""

from __future__ import annotations

import os
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from pathlib import Path

from config import load_config
from control.deps import blocked_reason, ready_missions, validate_dependency_graph
from control.mission_runner import start_mission_agent
from control.models import (
    AgentRole,
    ControlRun,
    Mission,
    MissionEvent,
    MissionPhase,
    MissionStatus,
    RunPhase,
    RunStatus,
    utc_now,
)
from control.completion_gates import assert_run_completable
from control.integration import integrate_run
from control.pytest_outcome import effective_pytest_passed, format_test_summary
from control.store_sync import apply_mission_to_run
from control.llm_planner import plan_missions
from control.review_pipeline import review_and_fix_loop, run_final_verification
from control.store import ControlStore
from ui.runtime_config import RUNTIME
from worktrees.manager import branch_name, create_worktree, worktree_dir


class RunController:
    def __init__(self, store: ControlStore) -> None:
        self._store = store
        self._active: dict[str, int] = {}
        self._lock = threading.Lock()

    def start_run(
        self,
        goal: str,
        *,
        max_concurrent: int = 3,
        model: str = "",
        provider: str = "cursor",
    ) -> ControlRun:
        cfg = load_config()
        public = RUNTIME.get_public()
        model_name = model or public.get("cursor_model") or "auto"
        run = self._store.create_run(
            goal,
            max_concurrent=max_concurrent,
            model=model_name,
            provider=provider,
        )
        threading.Thread(target=self._execute_run, args=(run.run_id,), daemon=True).start()
        return run

    def _execute_run(self, run_id: str) -> None:
        run = self._store.get(run_id)
        if not run:
            return
        cfg = load_config()
        repo_root = cfg.repo_root
        run.status = RunStatus.PLANNING
        self._store.update(run)
        try:
            plan = plan_missions(run.goal, repo_root)
            run.missions = [
                Mission(
                    id=item.id,
                    title=item.title,
                    description=item.objective,
                    role=item.role,
                    dependencies=item.dependencies,
                    allowed_paths=item.allowed_paths,
                    acceptance_criteria=item.acceptance_criteria,
                    verification_command=item.verification_command,
                    branch=branch_name(run_id, item.id),
                )
                for item in plan.missions
            ]
            validate_dependency_graph(run.missions)
        except Exception as exc:  # noqa: BLE001
            run.status = RunStatus.FAILED
            run.errors.append(str(exc))
            run.ended_at = utc_now()
            self._store.update(run)
            return

        run.status = RunStatus.RUNNING
        self._store.update(run)
        self._dispatch_loop(run_id, repo_root)

    def _dispatch_loop(self, run_id: str, repo_root: Path) -> None:
        while True:
            run = self._store.get(run_id)
            if not run:
                return
            with self._lock:
                active = self._active.get(run_id, 0)
            ready = ready_missions(run.missions)
            for mission in run.missions:
                if mission.status == MissionStatus.BLOCKED:
                    reason = blocked_reason(mission, run.missions)
                    if reason:
                        mission.progress = f"Waiting for: {reason}"

            slots = run.max_concurrent_agents - active
            for mission in ready[:slots]:
                if mission.status not in {MissionStatus.QUEUED, MissionStatus.READY}:
                    continue
                try:
                    wt = create_worktree(repo_root, run_id, mission.id)
                    mission.worktree_path = str(wt)
                    mission.status = MissionStatus.STARTING
                    mission.current_phase = MissionPhase.STARTING
                    self._store.update(run)
                    self._launch_mission(run_id, mission.id, repo_root)
                except Exception as exc:  # noqa: BLE001
                    mission.status = MissionStatus.FAILED
                    mission.error = str(exc)
                    mission.end_time = utc_now()
                    self._store.update(run)

            run = self._store.get(run_id)
            if not run:
                return
            if self._all_terminal(run.missions):
                self._integrate(run_id, repo_root)
                return
            running = any(
                m.status
                in {
                    MissionStatus.STARTING,
                    MissionStatus.RUNNING,
                    MissionStatus.VERIFYING,
                    MissionStatus.TESTING,
                    MissionStatus.FIXING,
                    MissionStatus.REVIEWING,
                }
                for m in run.missions
            )
            if not running and not ready and active == 0:
                blocked = [
                    m
                    for m in run.missions
                    if m.status
                    not in {
                        MissionStatus.COMPLETED,
                        MissionStatus.FAILED,
                        MissionStatus.CANCELLED,
                    }
                ]
                if blocked:
                    run.status = RunStatus.FAILED
                    run.errors.append("Run stalled with blocked missions")
                    run.ended_at = utc_now()
                    self._store.update(run)
                    return
            threading.Event().wait(0.5)

    def _launch_mission(self, run_id: str, mission_id: str, repo_root: Path) -> None:
        with self._lock:
            self._active[run_id] = self._active.get(run_id, 0) + 1

        run = self._store.get(run_id)
        if not run:
            return
        mission = next(m for m in run.missions if m.id == mission_id)
        log_dir = repo_root / ".worktrees" / run_id / "_logs"
        cursor_key = RUNTIME.get_public().get("cursor_api_key_configured")
        api_key = None
        if cursor_key:
            api_key = None  # use agent login / env; never load into run record

        def on_event(m: Mission, message: str, kind: str = "info", data=None) -> None:
            self._store.append_mission_event(
                run_id,
                m.id,
                MissionEvent(message=message, kind=kind, data=data or {}),
            )

        def on_complete(m: Mission) -> None:
            with self._lock:
                self._active[run_id] = max(0, self._active.get(run_id, 1) - 1)
            run2 = self._store.get(run_id)
            if run2:
                apply_mission_to_run(run2, m)
                self._store.update(run2)

        start_mission_agent(
            mission,
            goal=run.goal,
            repo_root=repo_root,
            model=run.model,
            cursor_api_key=api_key,
            log_dir=log_dir,
            on_event=on_event,
            on_complete=on_complete,
        )
        self._store.update(run)

    def _all_terminal(self, missions: list[Mission]) -> bool:
        if not missions:
            return True
        terminal = {
            MissionStatus.COMPLETED,
            MissionStatus.FAILED,
            MissionStatus.CANCELLED,
        }
        return all(m.status in terminal for m in missions)

    def _integrate(self, run_id: str, repo_root: Path) -> None:
        run = self._store.get(run_id)
        if not run:
            return
        from control.completion_gates import assert_mission_completable

        for mission in run.missions:
            if mission.status != MissionStatus.COMPLETED:
                run.status = RunStatus.FAILED
                run.errors.append(f"Mission {mission.id} reached integration without COMPLETED")
                run.ended_at = utc_now()
                self._store.update(run)
                return
            try:
                wt = Path(mission.worktree_path) if mission.worktree_path else Path(".")
                assert_mission_completable(mission, wt)
            except ValueError as exc:
                run.status = RunStatus.FAILED
                run.errors.append(f"Mission {mission.id}: {exc}")
                run.ended_at = utc_now()
                self._store.update(run)
                return
        failed = [m for m in run.missions if m.status == MissionStatus.FAILED]
        if failed:
            run.status = RunStatus.FAILED
            run.errors.append(f"{len(failed)} mission(s) failed")
            run.ended_at = utc_now()
            self._store.update(run)
            return

        integration_timeout = int(os.environ.get("SWIFY_INTEGRATION_TIMEOUT_SEC", "7200"))
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(
                    integrate_run,
                    run,
                    repo_root,
                    on_progress=self._store.update,
                )
                ok, message = future.result(timeout=integration_timeout)
        except FuturesTimeout:
            run.status = RunStatus.FAILED
            run.errors.append(f"Integration timed out after {integration_timeout}s")
            run.ended_at = utc_now()
            self._store.update(run)
            return
        except Exception as exc:  # noqa: BLE001
            run.status = RunStatus.FAILED
            run.errors.append(f"Integration error: {exc}")
            run.ended_at = utc_now()
            self._store.update(run)
            return
        self._store.update(run)
        if not ok:
            run.status = RunStatus.FAILED
            run.errors.append(message)
            run.ended_at = utc_now()
            self._store.update(run)
            return

        ok, message = review_and_fix_loop(run, repo_root)
        self._store.update(run)
        if not ok:
            run.status = RunStatus.FAILED
            run.errors.append(message)
            run.ended_at = utc_now()
            self._store.update(run)
            return

        integration_wt = Path(run.integration_worktree or "")
        verify = run_final_verification(run, integration_wt, repo_root)
        self._store.update(run)
        if not effective_pytest_passed(verify):
            run.status = RunStatus.FAILED
            run.errors.append(
                f"Final verification failed (exit {verify.exit_code}, {format_test_summary(verify)})"
            )
            run.ended_at = utc_now()
            self._store.update(run)
            return

        try:
            assert_run_completable(run, verify)
        except ValueError as exc:
            run.status = RunStatus.FAILED
            run.errors.append(str(exc))
            run.ended_at = utc_now()
            self._store.update(run)
            return

        run.run_phase = RunPhase.COMPLETE
        run.status = RunStatus.COMPLETED
        merged = len(run.integration.merged_missions) if run.integration else 0
        run.final_summary = (
            f"Run complete: {merged} mission branch(es) integrated, review approved, "
            f"final pytest {format_test_summary(verify)} in {verify.duration_seconds:.1f}s. {message}"
        )
        run.ended_at = utc_now()
        self._store.update(run)


STORE = ControlStore()
CONTROLLER = RunController(STORE)
