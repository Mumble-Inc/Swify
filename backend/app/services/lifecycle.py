"""The authoritative task and step lifecycle.

This is the *only* state machine in Swify. The desktop client reports observations and
renders what it is told; it does not decide when a step is done, and it never calls an
advance endpoint. That removes the previous design's two competing state machines (one
here, one in `App.tsx`) and with them the need for client-side duplicate-advance guards.

Phases:

    CREATED → CAPTURING → ANALYZING → GUIDING → WAITING_FOR_USER
                                                       ↓
                            COMPLETED ← ADVANCING ← VERIFYING
                                                       ↓
                                                    FAILED

Identity and ordering rules enforced here:

* Every observation carries an `observation_id` and a capture timestamp.
* An observation captured before the current step was activated is discarded, so a
  reading that was already in flight when a step changed cannot verify the new step.
* Verification names the `step_id` it is for; a result for any other step is discarded.
* A step advances exactly once, guarded by a per-step flag set under a per-task lock.
  Duplicate WebSocket messages, duplicate verifications, and concurrent observations
  therefore cannot double-advance.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from app.domain.observation import AxAvailability, Observation
from app.domain.plan import Plan, PlannedStep
from app.grounding.engine import GroundingResult, select_target
from app.planning.errors import PlanningError
from app.planning.planner import build_plan
from app.schemas.common import (
    GuidanceAction,
    StepStatus,
    TargetBounds,
    TaskPhase,
    utc_now,
)
from app.services.messages import (
    grounding_failure_message,
    step_mismatch_message,
    verification_failure_message,
)
from app.verification.engine import Outcome, verify_step
from app.ws.manager import ConnectionManager

logger = logging.getLogger(__name__)


@dataclass
class StepRecord:
    """Runtime state for one planned step."""

    spec: PlannedStep
    status: StepStatus = StepStatus.PENDING
    #: Bounds the user was actually shown. Verification compares focus against this.
    taught_target: TargetBounds | None = None
    #: Identity of the observation that produced `taught_target`.
    grounded_from: str = ""
    #: Set once when the step is left behind. The exactly-once advancement guard.
    advanced: bool = False
    activated_at: datetime | None = None
    completed_at: datetime | None = None
    #: Last grounding diagnostics, for the debug panel.
    grounding: dict | None = None
    #: How many observations this step has tried to ground against. The first failure
    #: asks for a fresh reading rather than telling the user something is wrong,
    #: because the stored snapshot predates whatever the last step changed.
    grounding_attempts: int = 0
    #: Digest of the last guide sent. Re-grounding runs on every observation while a
    #: target is missing, and without this the client would receive the same message
    #: several times a second.
    last_guide_digest: str = ""
    #: Overrides instruction on the next guide emit after a recoverable mismatch.
    recovery_hint: str = ""


@dataclass
class TaskRecord:
    task_id: str
    session_id: str
    goal: str
    phase: TaskPhase = TaskPhase.CREATED
    plan: Plan | None = None
    steps: list[StepRecord] = field(default_factory=list)
    current_index: int = -1
    #: Most recent full observation, used for grounding.
    observation: Observation | None = None
    #: Serialises everything that can change task state.
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)
    #: User-facing explanation when `phase == FAILED`.
    failure: str = ""
    #: Last `guide` event payload so REST clients can render without racing WebSocket.
    last_guide: dict | None = None

    @property
    def current(self) -> StepRecord | None:
        if 0 <= self.current_index < len(self.steps):
            return self.steps[self.current_index]
        return None


class TaskNotFound(Exception):
    pass


class LifecycleService:
    """Owns every task. All mutations go through here."""

    def __init__(self, ws: ConnectionManager) -> None:
        self._ws = ws
        self._tasks: dict[str, TaskRecord] = {}
        self._sessions: dict[str, datetime] = {}

    # ---------------------------------------------------------------- sessions

    def create_session(self) -> str:
        session_id = f"ses_{uuid.uuid4().hex[:12]}"
        self._sessions[session_id] = utc_now()
        return session_id

    def session_exists(self, session_id: str) -> bool:
        return session_id in self._sessions

    # ------------------------------------------------------------------- tasks

    def get(self, task_id: str) -> TaskRecord:
        task = self._tasks.get(task_id)
        if task is None:
            raise TaskNotFound(task_id)
        return task

    def task_state(self, task_id: str) -> dict:
        return self._state_payload(self.get(task_id))

    async def start_lesson(
        self,
        session_id: str,
        goal: str,
        observation: Observation,
    ) -> TaskRecord:
        """Create a task, plan it against the current screen, and guide step one."""
        task = TaskRecord(
            task_id=f"task_{uuid.uuid4().hex[:12]}",
            session_id=session_id,
            goal=goal.strip(),
        )
        self._tasks[task.task_id] = task

        async with task.lock:
            task.observation = observation
            task.phase = TaskPhase.ANALYZING
            await self._emit(task, "task_state", self._state_payload(task))

            try:
                plan = await build_plan(task.goal, observation)
            except PlanningError as exc:
                return await self._fail(task, str(exc))

            task.plan = plan
            if plan.goal_already_satisfied or not plan.steps:
                if plan.goal_already_satisfied:
                    await self._complete(task)
                    return task
                return await self._fail(
                    task,
                    "I couldn't break that into steps. Try describing it more specifically.",
                )

            task.steps = [StepRecord(spec=spec) for spec in plan.steps]
            await self._activate(task, 0, from_observation=observation)
        return task

    async def submit_observation(
        self,
        task_id: str,
        observation: Observation,
    ) -> None:
        """Apply one observation: refresh guidance, or verify and advance."""
        task = self.get(task_id)
        async with task.lock:
            if task.phase in {TaskPhase.COMPLETED, TaskPhase.FAILED}:
                return

            step = task.current
            if step is None:
                return

            # A reading taken while a different step was on screen describes the
            # previous step's world, and applying it could verify the current step
            # against evidence the user produced for an earlier one.
            if (
                observation.for_step_id is not None
                and observation.for_step_id != step.spec.id
            ):
                logger.debug(
                    "discarding observation %s for stale step %s (current %s)",
                    observation.observation_id,
                    observation.for_step_id,
                    step.spec.id,
                )
                return

            if observation.ax.availability == AxAvailability.OK and observation.ax.elements:
                task.observation = observation
            elif task.observation is None:
                task.observation = observation

            task.updated_at = utc_now()

            # Re-ground when the step was never successfully grounded: the app may have
            # only just come to the front.
            if step.taught_target is None and observation.ax.usable:
                await self._ground_and_guide(task, step, observation)

            await self._verify_and_maybe_advance(task, step, observation)

    async def cancel(self, task_id: str) -> None:
        task = self.get(task_id)
        async with task.lock:
            if task.phase in {TaskPhase.COMPLETED, TaskPhase.FAILED}:
                return
            task.phase = TaskPhase.FAILED
            task.failure = "Lesson cancelled."
            task.updated_at = utc_now()
            await self._emit(task, "task_state", self._state_payload(task))

    # --------------------------------------------------------------- internals

    async def _activate(
        self,
        task: TaskRecord,
        index: int,
        *,
        from_observation: Observation | None = None,
    ) -> None:
        """Make step `index` current and guide it. Caller holds the lock.

        Grounding uses the observation that just proved the previous step only when
        that observation still carries a full Accessibility tree. A focus-only poll
        describes keyboard focus, not the page that just appeared, so it must not
        be reused — the client is asked for a fresh snapshot instead.
        """
        if index >= len(task.steps):
            await self._complete(task)
            return

        index = await self._skip_satisfied_steps(
            task, index, from_observation=from_observation
        )
        if index >= len(task.steps):
            await self._complete(task)
            return

        for i, record in enumerate(task.steps):
            if i < index and record.status != StepStatus.COMPLETED:
                record.status = StepStatus.SKIPPED

        task.current_index = index
        step = task.steps[index]
        step.status = StepStatus.ACTIVE
        step.activated_at = utc_now()
        task.phase = TaskPhase.GUIDING
        task.updated_at = utc_now()

        snap = None
        if from_observation is not None and from_observation.ax.usable:
            snap = from_observation
            task.observation = from_observation
        elif index == 0:
            snap = task.observation

        if snap is not None and snap.ax.usable:
            await self._ground_and_guide(task, step, snap)
            return

        task.phase = TaskPhase.CAPTURING
        await self._emit(
            task,
            "observation_request",
            {
                "need_snapshot": True,
                "need_frame": snap is None or not snap.ax.usable,
                "step_id": step.spec.id,
            },
        )

    async def _skip_satisfied_steps(
        self,
        task: TaskRecord,
        index: int,
        *,
        from_observation: Observation | None,
    ) -> int:
        """Advance past steps already satisfied on the current screen."""
        observation = from_observation or task.observation
        if observation is None:
            return index
        while index < len(task.steps):
            step = task.steps[index]
            if step.advanced:
                index += 1
                continue
            outcome = verify_step(
                step.spec,
                observation,
                taught_target=step.taught_target,
            )
            if outcome.outcome != Outcome.PASSED:
                break
            step.advanced = True
            step.status = StepStatus.COMPLETED
            step.completed_at = utc_now()
            await self._emit(
                task,
                "step_completed",
                {"step_id": step.spec.id, "evidence": outcome.evidence},
            )
            index += 1
        return index

    async def _ground_and_guide(
        self,
        task: TaskRecord,
        step: StepRecord,
        observation: Observation,
    ) -> None:
        """Resolve the step's target and send guidance. Caller holds the lock."""
        step.grounding_attempts += 1
        result = await _ground(step.spec, observation)
        step.grounding = result.diagnostics() if result else None

        if result is None:
            # An observe-only step points at nothing by design.
            step.taught_target = None
            step.grounded_from = observation.observation_id
        elif result.found:
            step.taught_target = result.target
            step.grounded_from = observation.observation_id
        else:
            step.taught_target = None
            step.grounded_from = ""
            if step.grounding_attempts == 1:
                # The stored snapshot predates whatever the previous step changed, so
                # ask for a current one before claiming anything is wrong.
                task.phase = TaskPhase.CAPTURING
                await self._emit(
                    task,
                    "observation_request",
                    {"need_snapshot": True, "need_frame": False, "step_id": step.spec.id},
                )
                return

        step.status = StepStatus.WAITING_FOR_USER
        task.phase = TaskPhase.WAITING_FOR_USER
        task.updated_at = utc_now()

        payload = self._guide_payload(task, step, result, observation)
        digest = f"{payload['instruction']}|{payload['target']}"
        if digest == step.last_guide_digest:
            return
        step.last_guide_digest = digest
        task.last_guide = payload
        await self._emit(task, "guide", payload)

    async def _verify_and_maybe_advance(
        self,
        task: TaskRecord,
        step: StepRecord,
        observation: Observation,
    ) -> None:
        """Check the step's requirement; advance at most once. Caller holds the lock."""
        if step.advanced:
            return

        task.phase = TaskPhase.VERIFYING
        outcome = verify_step(
            step.spec,
            observation,
            taught_target=step.taught_target,
        )

        await self._emit(
            task,
            "verification",
            {
                "step_id": step.spec.id,
                "observation_id": observation.observation_id,
                "outcome": outcome.outcome.value,
                "evidence": outcome.evidence,
            },
        )

        if outcome.outcome == Outcome.FAILED:
            await self._fail(task, verification_failure_message(outcome.evidence))
            return

        if outcome.outcome == Outcome.MISMATCH:
            step.recovery_hint = step_mismatch_message(step.spec.verify, outcome)
            step.last_guide_digest = ""
            task.phase = TaskPhase.WAITING_FOR_USER
            await self._ground_and_guide(task, step, observation)
            return

        if outcome.outcome in {Outcome.PENDING, Outcome.UNCERTAIN}:
            task.phase = TaskPhase.WAITING_FOR_USER
            return

        if outcome.outcome != Outcome.PASSED:
            task.phase = TaskPhase.WAITING_FOR_USER
            return

        step.recovery_hint = ""

        # Exactly-once: the flag is set before any await that could interleave, and the
        # per-task lock means no other observation can be between this check and the set.
        step.advanced = True
        step.status = StepStatus.COMPLETED
        step.completed_at = utc_now()
        task.phase = TaskPhase.ADVANCING
        task.updated_at = utc_now()

        await self._emit(
            task,
            "step_completed",
            {"step_id": step.spec.id, "evidence": outcome.evidence},
        )
        await self._activate(
            task, task.current_index + 1, from_observation=observation
        )

    async def _complete(self, task: TaskRecord) -> None:
        task.phase = TaskPhase.COMPLETED
        task.current_index = len(task.steps)
        task.updated_at = utc_now()
        await self._emit(task, "task_completed", self._state_payload(task))

    async def _fail(self, task: TaskRecord, message: str) -> TaskRecord:
        task.phase = TaskPhase.FAILED
        task.failure = message
        task.updated_at = utc_now()
        await self._emit(
            task,
            "task_failed",
            {**self._state_payload(task), "message": message},
        )
        return task

    async def _emit(self, task: TaskRecord, event: str, payload: dict) -> None:
        await self._ws.broadcast(
            task.session_id,
            {
                "type": event,
                "session_id": task.session_id,
                "task_id": task.task_id,
                "payload": payload,
            },
        )

    # ---------------------------------------------------------------- payloads

    def _guide_payload(
        self,
        task: TaskRecord,
        step: StepRecord,
        result: GroundingResult | None,
        observation: Observation,
    ) -> dict:
        found = result is None or result.found
        return {
            "task_id": task.task_id,
            "step_id": step.spec.id,
            "step_number": step.spec.index + 1,
            "step_total": len(task.steps),
            "instruction": (
                step.recovery_hint
                if step.recovery_hint
                else step.spec.instruction
                if found
                else grounding_failure_message(
                    result.reason if result else "",
                    observation,
                )
            ),
            "action": step.spec.action.value,
            "target_found": found and step.taught_target is not None,
            "target": step.taught_target.model_dump() if step.taught_target else None,
            "target_label": result.label if result else "",
            "target_confidence": round(result.confidence, 3) if result else 0.0,
            "coordinate_space": "logical_global",
            "observation_id": observation.observation_id,
            "display": observation.display.model_dump(),
            "recoverable": not found,
        }

    def _state_payload(self, task: TaskRecord) -> dict:
        return {
            "task_id": task.task_id,
            "session_id": task.session_id,
            "goal": task.goal,
            "phase": task.phase.value,
            "summary": task.plan.summary if task.plan else "",
            "intent": task.plan.intent if task.plan else "",
            "current_step_id": task.current.spec.id if task.current else None,
            "failure": task.failure,
            "steps": [
                {
                    "id": record.spec.id,
                    "index": record.spec.index,
                    "title": record.spec.title,
                    "instruction": record.spec.instruction,
                    "status": record.status.value,
                    "target_found": record.taught_target is not None,
                }
                for record in task.steps
            ],
            "current_guide": task.last_guide,
        }

    def diagnostics(self, task_id: str) -> dict:
        task = self.get(task_id)
        observation = task.observation
        return {
            "task_id": task.task_id,
            "phase": task.phase.value,
            "goal": task.goal,
            "intent": task.plan.intent if task.plan else "",
            "observation": {
                "observation_id": observation.observation_id if observation else "",
                "app_name": observation.ax.app_name if observation else "",
                "availability": observation.ax.availability.value if observation else "",
                "element_count": len(observation.ax.elements) if observation else 0,
                "ax_elapsed_ms": observation.ax.elapsed_ms if observation else 0.0,
                "frame_ref": observation.frame_ref if observation else "",
                "display": observation.display.model_dump() if observation else {},
            },
            "steps": [
                {
                    "id": record.spec.id,
                    "status": record.status.value,
                    "advanced": record.advanced,
                    "verify_kind": record.spec.verify.kind.value,
                    "taught_target": (
                        record.taught_target.model_dump() if record.taught_target else None
                    ),
                    "grounded_from": record.grounded_from,
                    "grounding": record.grounding,
                }
                for record in task.steps
            ],
        }


async def _ground(
    step: PlannedStep,
    observation: Observation,
) -> GroundingResult | None:
    """Grounding for a step, or None when the step points at nothing.

    Accessibility is tried alone first. A vision call only happens when that produced
    no confident answer *and* a frame is available, so the expensive path costs nothing
    in the common case.
    """
    if step.target is None:
        return None

    result = select_target(observation, step.target)
    if result.found or observation.frame is None:
        return result

    from app.grounding.vlm import vlm_candidates

    extra = await vlm_candidates(observation, step.target)
    if not extra:
        return result
    return select_target(observation, step.target, extra_candidates=extra)
