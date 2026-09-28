"""Task lifecycle orchestration (API-facing, AI-agnostic)."""

from __future__ import annotations

from app.ai.coordinates import align_bounds_to_capture_space
from app.ai.router import AIBundle, bundle_for_task
from app.ai.scenario_ids import GOOGLE_SEARCH_SCENARIO
from app.services.guidance_debug import get_guidance_debug, record_guidance_debug
from app.services.verification_debug import record_verification_attempt
from app.ai.vision.pipeline import resolve_pipeline_source
from app.services.guidance_pipeline import (
    apply_live_analysis_failure_messaging,
    build_pipeline_meta,
    guide_payload_with_pipeline,
    merge_performance_into_pipeline,
    strip_invalid_guidance_target,
    suppress_scenario_fallback_grounding,
)
from app.ai.tutor.service import normalize_tutoring_request
from app.ai.stubs import new_id
from app.ai.verification_context import enrich_verification_request
from app.core.errors import bad_request, not_found
from app.schemas.common import (
    GuidanceInstruction,
    ScreenCaptureMeta,
    StepStatus,
    Task,
    TaskState,
    TaskStatus,
    TaskStep,
    UserActionEvent,
    VerificationRequest,
    VerificationResult,
    utc_now,
)
from app.schemas.ws import (
    WsServerMessageType,
    guide_payload,
    server_message,
    task_state_payload,
    verification_payload,
)
from app.storage.sqlite import SqliteStore
from app.ws.manager import ConnectionManager


class TaskService:
    def __init__(
        self,
        store: SqliteStore,
        ws: ConnectionManager,
    ) -> None:
        self._store = store
        self._ws = ws

    @staticmethod
    def _bundle(state: TaskState) -> AIBundle:
        return bundle_for_task(state)

    def create_task(
        self,
        session_id: str,
        goal: str,
        *,
        tutor_response: str | None = None,
    ) -> TaskState:
        if not self._store.get_session(session_id):
            raise not_found("Session", session_id)
        task_id = new_id("task")
        task = Task(id=task_id, session_id=session_id, goal=goal, status=TaskStatus.CREATED)
        bundle = bundle_for_task(
            TaskState(
                task_id=task_id,
                session_id=session_id,
                goal=goal,
                status=TaskStatus.CREATED,
            )
        )
        state = TaskState(
            task_id=task_id,
            session_id=session_id,
            goal=goal,
            status=TaskStatus.CREATED,
            scenario_id=bundle.scenario_id,
            steps=[],
            tutor_response=tutor_response,
            updated_at=utc_now(),
        )
        self._store.save_task(task, state)
        return state

    async def create_task_from_user_request(self, session_id: str, user_request: str) -> TaskState:
        turn = await normalize_tutoring_request(user_request)
        if not turn.ready_for_task:
            raise bad_request(turn.response)
        tutor_response = turn.response.strip() or None
        state = self.create_task(
            session_id,
            turn.goal or user_request.strip(),
            tutor_response=tutor_response,
        )
        if turn.scenario_id and turn.scenario_id != state.scenario_id:
            row = self._store.get_task(state.task_id)
            if row:
                task, state = row
                state.scenario_id = turn.scenario_id
                self._persist(task, state)
        return state

    def get_task_state(self, task_id: str) -> TaskState:
        row = self._store.get_task(task_id)
        if not row:
            raise not_found("Task", task_id)
        _, state = row
        return state

    async def start_task(self, task_id: str) -> TaskState:
        row = self._store.get_task(task_id)
        if not row:
            raise not_found("Task", task_id)
        task, state = row
        if state.status not in {TaskStatus.CREATED, TaskStatus.RUNNING}:
            raise bad_request(f"Task cannot be started from status {state.status}")

        bundle = self._bundle(state)
        plan_kwargs: dict = {}
        frame_ref = self._frame_ref(state).strip()
        if frame_ref and bundle.scenario_id == GOOGLE_SEARCH_SCENARIO:
            from app.ai.deterministic.google_page_state import (
                detect_page_state_from_frame,
                plan_page_state_for_task,
            )

            plan_kwargs["page_state"] = plan_page_state_for_task(
                frame_ref=frame_ref,
                detected=detect_page_state_from_frame(frame_ref),
            )

        steps = await bundle.planner.plan_steps(state.goal, **plan_kwargs)
        if not steps:
            raise bad_request("Planner returned no steps")

        state.scenario_id = bundle.scenario_id
        state.steps = steps
        state.status = TaskStatus.RUNNING
        state.updated_at = utc_now()
        await self._activate_step(task, state, steps[0].id)
        return state

    async def observe_screen(
        self,
        task_id: str,
        screen: ScreenCaptureMeta,
        *,
        refresh_guide: bool = False,
    ) -> TaskState:
        row = self._store.get_task(task_id)
        if not row:
            raise not_found("Task", task_id)
        task, state = row
        state.screen = screen
        state.updated_at = utc_now()

        if refresh_guide and state.current_step_id:
            step = self._step(state, state.current_step_id)
            if step and step.status == StepStatus.ACTIVE:
                ai = self._bundle(state)
                guidance = await self._build_guidance(ai, state, step)
                step.guidance = guidance
                self._persist(task, state)
                await self._ws.broadcast(
                    state.session_id,
                    server_message(
                        WsServerMessageType.GUIDE,
                        session_id=state.session_id,
                        task_id=task_id,
                        payload=TaskService.guide_ws_payload(task_id, guidance),
                    ),
                )
                return state

        self._persist(task, state)
        return state

    async def ingest_event(self, task_id: str, event: UserActionEvent) -> TaskState:
        row = self._store.get_task(task_id)
        if not row:
            raise not_found("Task", task_id)
        task, state = row
        self._store.append_event(task_id, event)
        if state.status == TaskStatus.WAITING_FOR_USER:
            state.status = TaskStatus.RUNNING
            state.updated_at = utc_now()
            self._persist(task, state)
            await self._ws.broadcast(
                state.session_id,
                server_message(
                    WsServerMessageType.WAITING_FOR_USER,
                    session_id=state.session_id,
                    task_id=task_id,
                    payload={"received": True, "event_type": event.type.value},
                ),
            )
        return state

    async def verify_task(self, task_id: str, request: VerificationRequest) -> VerificationResult:
        import time

        t0 = time.perf_counter()
        row = self._store.get_task(task_id)
        if not row:
            raise not_found("Task", task_id)
        task, state = row
        step = self._step(state, request.step_id)
        if not step:
            raise bad_request(f"Unknown step_id: {request.step_id}")

        verify_events: list[str] = ["verification_started"]
        state.status = TaskStatus.VERIFYING
        step.status = StepStatus.VERIFYING
        state.updated_at = utc_now()
        self._persist(task, state)
        await self._ws.broadcast(
            state.session_id,
            server_message(
                WsServerMessageType.VERIFICATION_STARTED,
                session_id=state.session_id,
                task_id=task_id,
                payload={"step_id": request.step_id},
            ),
        )

        ai = self._bundle(state)
        screen_updated = state.updated_at.isoformat() if state.updated_at else None
        enriched = enrich_verification_request(
            request,
            store=self._store,
            task_id=task_id,
            goal=state.goal,
            screen_frame_ref=self._frame_ref(state),
            screen_updated_at=screen_updated,
        )
        from app.ai.deterministic.google_search import NAV_OPEN_ADDRESS

        fast_ax = (
            request.step_id == NAV_OPEN_ADDRESS
            and enriched.context.get("address_bar_focused") is True
        )
        t_analyze = time.perf_counter()
        if fast_ax:
            understanding = {
                "source": "ax_fast_path",
                "elements": [],
                "image_ref": self._frame_ref(state),
            }
            analyze_ms = round((time.perf_counter() - t_analyze) * 1000, 2)
            verify_events.append("verification_fast_ax")
        else:
            understanding = await ai.screen.analyze_frame(
                self._frame_ref(state),
                self._analysis_context(state, request.step_id, "verify"),
            )
            analyze_ms = round((time.perf_counter() - t_analyze) * 1000, 2)
        t_verify = time.perf_counter()
        result = await ai.verifier.verify(enriched, understanding=understanding)
        verify_ms = round((time.perf_counter() - t_verify) * 1000, 2)
        verify_events.append("verification_result")
        await self._ws.broadcast(
            state.session_id,
            server_message(
                WsServerMessageType.VERIFICATION_RESULT,
                session_id=state.session_id,
                task_id=task_id,
                payload=verification_payload(result),
            ),
        )

        if result.status.value == "passed":
            step.status = StepStatus.COMPLETED
            # Step done; client should call /advance. Avoid leaving task stuck in verifying.
            state.status = TaskStatus.RUNNING
            verify_events.append("step_completed")
            await self._ws.broadcast(
                state.session_id,
                server_message(
                    WsServerMessageType.STEP_COMPLETED,
                    session_id=state.session_id,
                    task_id=task_id,
                    payload={"step_id": step.id},
                ),
            )
        else:
            step.status = StepStatus.ACTIVE
            state.status = TaskStatus.WAITING_FOR_USER
            guidance = await self._build_guidance(ai, state, step)
            step.guidance = guidance
            await self._ws.broadcast(
                state.session_id,
                server_message(
                    WsServerMessageType.GUIDE,
                    session_id=state.session_id,
                    task_id=task_id,
                    payload={
                        **TaskService.guide_ws_payload(task_id, guidance),
                        "retry": True,
                        "verification_message": result.message,
                    },
                ),
            )
        state.updated_at = utc_now()
        self._persist(task, state)
        record_verification_attempt(
            task_id,
            {
                "step_id": request.step_id,
                "verification": {
                    "step_id": request.step_id,
                    "action_detected": bool(enriched.context.get("events")),
                    "verification_frame": enriched.context.get("verification_frame_ref"),
                    "guidance_frame": enriched.context.get("guidance_frame_ref"),
                    "expected_state": result.details.get("expected_state")
                    if isinstance(result.details, dict)
                    else None,
                    "observed_state": result.details.get("observed_state")
                    if isinstance(result.details, dict)
                    else result.observed_action,
                    "result": result.status.value,
                    "reason": result.message,
                    "evidence": (
                        result.details.get("evidence")
                        if isinstance(result.details, dict)
                        else None
                    ),
                },
                "events": verify_events,
                "performance": {
                    "screen_analyze_ms": analyze_ms,
                    "verification_ms": verify_ms,
                    "total_verify_ms": round((time.perf_counter() - t0) * 1000, 2),
                },
            },
        )
        return result

    async def advance_task(self, task_id: str) -> TaskState:
        row = self._store.get_task(task_id)
        if not row:
            raise not_found("Task", task_id)
        task, state = row
        current = self._current_step(state)
        if not current:
            raise bad_request("No active step to advance from")

        if current.status != StepStatus.COMPLETED:
            raise bad_request("Current step must be verified before advancing")

        next_step = self._next_step(state, current)
        if not next_step:
            state.status = TaskStatus.COMPLETED
            state.current_step_id = None
            state.updated_at = utc_now()
            self._persist(task, state)
            await self._ws.broadcast(
                state.session_id,
                server_message(
                    WsServerMessageType.TASK_COMPLETED,
                    session_id=state.session_id,
                    task_id=task_id,
                    payload=task_state_payload(state),
                ),
            )
            return state

        await self._ws.broadcast(
            state.session_id,
            server_message(
                WsServerMessageType.NEXT_STEP,
                session_id=state.session_id,
                task_id=task_id,
                payload={"step_id": next_step.id},
            ),
        )
        record_verification_attempt(
            task_id,
            {"events": ["next_step"], "step_id": next_step.id},
        )
        await self._activate_step(task, state, next_step.id)
        return state

    async def _activate_step(self, task: Task, state: TaskState, step_id: str) -> None:
        step = self._step(state, step_id)
        if not step:
            raise bad_request(f"Unknown step_id: {step_id}")
        for s in state.steps:
            if s.id != step_id and s.status == StepStatus.ACTIVE:
                s.status = StepStatus.PENDING
        step.status = StepStatus.ACTIVE
        state.current_step_id = step_id
        state.status = TaskStatus.WAITING_FOR_USER
        state.updated_at = utc_now()

        ai = self._bundle(state)
        guidance = await self._build_guidance(ai, state, step)
        step.guidance = guidance
        task.status = state.status
        self._persist(task, state)

        await self._ws.broadcast(
            state.session_id,
            server_message(
                WsServerMessageType.TASK_STARTED,
                session_id=state.session_id,
                task_id=task.id,
                payload=task_state_payload(state),
            ),
        )
        await self._ws.broadcast(
            state.session_id,
            server_message(
                WsServerMessageType.GUIDE,
                session_id=state.session_id,
                task_id=task.id,
                payload=TaskService.guide_ws_payload(task.id, guidance),
            ),
        )
        await self._ws.broadcast(
            state.session_id,
            server_message(
                WsServerMessageType.WAITING_FOR_USER,
                session_id=state.session_id,
                task_id=task.id,
                payload={"step_id": step_id},
            ),
        )

    @staticmethod
    def _frame_ref(state: TaskState) -> str:
        if state.screen and state.screen.frame_ref:
            return state.screen.frame_ref
        return ""

    @staticmethod
    def _analysis_context(state: TaskState, step_id: str, phase: str) -> dict:
        context: dict = {
            "goal": state.goal,
            "step_id": step_id,
            "phase": phase,
            "scenario_id": state.scenario_id,
        }
        if state.screen:
            context["display_width"] = state.screen.display_width
            context["display_height"] = state.screen.display_height
            context["scale_factor"] = state.screen.scale_factor
            context["coordinate_space"] = state.screen.coordinate_space
            if state.screen.capture_origin_x is not None:
                context["capture_origin_x"] = state.screen.capture_origin_x
            if state.screen.capture_origin_y is not None:
                context["capture_origin_y"] = state.screen.capture_origin_y
        step = TaskService._step(state, step_id)
        if step:
            context["step_title"] = step.title
            context["step_description"] = step.description
        return context

    async def _build_guidance(
        self,
        ai: AIBundle,
        state: TaskState,
        step: TaskStep,
    ) -> GuidanceInstruction:
        import time

        perf: dict[str, float] = {}
        t0 = time.perf_counter()
        understanding = await ai.screen.analyze_frame(
            self._frame_ref(state),
            self._analysis_context(state, step.id, "guide"),
        )
        if state.screen:
            if state.screen.capture_origin_x is not None:
                understanding["capture_origin_x"] = state.screen.capture_origin_x
            if state.screen.capture_origin_y is not None:
                understanding["capture_origin_y"] = state.screen.capture_origin_y
        perf["screen_analyze_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        chrome_meta = understanding.get("chrome_validation") or {}
        if chrome_meta.get("validation_ms") is not None:
            perf["validation_ms"] = chrome_meta["validation_ms"]
        recovery = chrome_meta.get("recovery") or {}
        scan = recovery.get("scan") or {}
        if scan.get("recovery_ms") is not None:
            perf["recovery_ms"] = scan["recovery_ms"]
        gen = scan.get("generation") or {}
        if gen.get("generation_ms") is not None:
            perf["recovery_generation_ms"] = gen["generation_ms"]
        if understanding.get("vlm_ms") is not None:
            perf["vlm_ms"] = understanding["vlm_ms"]

        t1 = time.perf_counter()
        grounded = await ai.grounding.ground_target(step, understanding)
        perf["grounding_ms"] = round((time.perf_counter() - t1) * 1000, 2)
        pipeline_source = resolve_pipeline_source(understanding)
        grounded = suppress_scenario_fallback_grounding(
            grounded,
            pipeline_source=pipeline_source,
            screen=state.screen,
        )
        t2 = time.perf_counter()
        instruction = await ai.guidance.generate_guidance(step, understanding, grounded)
        perf["guidance_ms"] = round((time.perf_counter() - t2) * 1000, 2)
        perf["total_guidance_build_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        instruction = apply_live_analysis_failure_messaging(
            instruction,
            pipeline_source=pipeline_source,
            screen=state.screen,
            understanding=understanding,
            step=step,
        )
        raw_target = instruction.target
        aligned_target = align_bounds_to_capture_space(
            instruction.target,
            understanding=understanding,
            screen=state.screen,
        )
        if aligned_target != raw_target:
            instruction = instruction.model_copy(update={"target": aligned_target})

        instruction, strip_reason = strip_invalid_guidance_target(
            instruction,
            screen=state.screen,
        )
        pipeline = merge_performance_into_pipeline(
            build_pipeline_meta(
                understanding=understanding,
                grounded=grounded,
                step=step,
                target_stripped_reason=strip_reason,
            ),
            perf,
        )
        record_guidance_debug(
            state.task_id,
            {
                "task_id": state.task_id,
                "step_id": step.id,
                "guidance_frame_captured_at": utc_now().isoformat(),
                "frame_ref": state.screen.frame_ref if state.screen else "",
                "screen": state.screen.model_dump(mode="json") if state.screen else None,
                "performance": perf,
                "pipeline": pipeline,
                "guidance_target_raw": (
                    raw_target.model_dump(mode="json") if raw_target else None
                ),
                "guidance_target": (
                    instruction.target.model_dump(mode="json")
                    if instruction.target
                    else None
                ),
                "coordinate_space": instruction.coordinate_space,
            },
        )

        return instruction

    @staticmethod
    def guide_ws_payload(task_id: str, instruction: GuidanceInstruction) -> dict:
        debug = get_guidance_debug(task_id)
        pipeline = debug.get("pipeline") if debug else None
        if pipeline:
            return guide_payload_with_pipeline(instruction, pipeline)
        return guide_payload(instruction)

    def _persist(self, task: Task, state: TaskState) -> None:
        task.status = state.status
        self._store.save_task(task, state)

    @staticmethod
    def _step(state: TaskState, step_id: str) -> TaskStep | None:
        for step in state.steps:
            if step.id == step_id:
                return step
        return None

    @staticmethod
    def _current_step(state: TaskState) -> TaskStep | None:
        if not state.current_step_id:
            return None
        return TaskService._step(state, state.current_step_id)

    @staticmethod
    def _next_step(state: TaskState, current: TaskStep) -> TaskStep | None:
        for step in sorted(state.steps, key=lambda s: s.index):
            if step.index > current.index and step.status != StepStatus.COMPLETED:
                return step
        return None
