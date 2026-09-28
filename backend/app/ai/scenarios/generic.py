"""Generic scenario — text-only guidance, no fabricated screen coordinates."""

from __future__ import annotations

from app.ai.protocols import GuidanceGenerator, TaskPlanner, Verifier
from app.schemas.common import (
    GroundedTarget,
    GuidanceAction,
    GuidanceInstruction,
    StepStatus,
    TaskStep,
    VerificationRequest,
    VerificationResult,
    VerificationStatus,
)


class GenericTaskPlanner:
    async def plan_steps(self, goal: str, **kwargs: object) -> list[TaskStep]:
        return [
            TaskStep(
                id="step-1",
                index=0,
                title="Start working toward your goal",
                description=f"Follow Swify's guidance for: {goal}",
                status=StepStatus.PENDING,
            ),
        ]


class GenericScreenUnderstanding:
    async def analyze_frame(self, image_ref: str, context: dict) -> dict:
        return {
            "elements": [],
            "image_ref": image_ref,
            "scenario": "generic",
            "stub": True,
            "message": "Screen understanding not configured for this scenario yet.",
        }


class GenericGuidanceGenerator:
    async def generate_guidance(
        self,
        step: TaskStep,
        understanding: dict | None,
        grounded: GroundedTarget | None = None,
    ) -> GuidanceInstruction:
        from app.ai.guidance_common import guidance_from_grounded

        action = GuidanceAction.WAIT
        if grounded and grounded.action:
            action = grounded.action
        return guidance_from_grounded(
            step,
            grounded,
            instruction=step.description or step.title,
            fallback_action=action,
        )


class GenericVerifier:
    async def verify(
        self,
        request: VerificationRequest,
        understanding: dict | None,
    ) -> VerificationResult:
        events = request.context.get("events") or []
        passed = len(events) > 0 and request.context.get("simulate_failure") is not True
        return VerificationResult(
            step_id=request.step_id,
            status=VerificationStatus.PASSED if passed else VerificationStatus.FAILED,
            message="User action recorded." if passed else "Perform the guided action, then verify again.",
            expected_action="user_action",
            observed_action=f"{len(events)} event(s)" if events else "none",
            details={"scenario": request.context.get("scenario"), "stub": True},
        )
