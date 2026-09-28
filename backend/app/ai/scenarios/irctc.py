"""IRCTC scenario scaffold — planning + contracts without fake screen coordinates."""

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

from app.ai.scenario_ids import IRCTC_SCENARIO


class IrctcTaskPlanner:
    async def plan_steps(self, goal: str, **kwargs: object) -> list[TaskStep]:
        return [
            TaskStep(
                id="step-1",
                index=0,
                title="Open IRCTC",
                description="Navigate to the IRCTC website and open the login or booking page.",
                status=StepStatus.PENDING,
            ),
            TaskStep(
                id="step-2",
                index=1,
                title="Search trains",
                description="Enter origin, destination, and travel date, then search for trains.",
                status=StepStatus.PENDING,
            ),
            TaskStep(
                id="step-3",
                index=2,
                title="Select and book",
                description="Choose a train class and complete booking per IRCTC prompts.",
                status=StepStatus.PENDING,
            ),
        ]


class IrctcScreenUnderstanding:
    async def analyze_frame(self, image_ref: str, context: dict) -> dict:
        return {
            "elements": [],
            "image_ref": image_ref,
            "scenario": IRCTC_SCENARIO,
            "ready": False,
            "message": "IRCTC screen understanding is not implemented yet; desktop may send frame_ref.",
        }


class IrctcGuidanceGenerator:
    async def generate_guidance(
        self,
        step: TaskStep,
        understanding: dict | None,
        grounded: GroundedTarget | None = None,
    ) -> GuidanceInstruction:
        from app.ai.guidance_common import guidance_from_grounded

        action = GuidanceAction.CLICK if grounded and grounded.bounds else GuidanceAction.WAIT
        return guidance_from_grounded(
            step,
            grounded,
            instruction=step.description or step.title,
            fallback_action=action,
        )


class IrctcVerifier:
    async def verify(
        self,
        request: VerificationRequest,
        understanding: dict | None,
    ) -> VerificationResult:
        if request.context.get("scenario") != IRCTC_SCENARIO:
            return VerificationResult(
                step_id=request.step_id,
                status=VerificationStatus.INCONCLUSIVE,
                message="IRCTC verifier requires irctc_train_booking scenario context.",
                expected_action="scenario-specific user action",
                observed_action="unknown",
            )
        events = request.context.get("events") or []
        step_events = [e for e in events if e.get("step_id") == request.step_id]
        if request.context.get(f"{request.step_id}_complete") is True:
            return VerificationResult(
                step_id=request.step_id,
                status=VerificationStatus.PASSED,
                message="Step marked complete by client context.",
                expected_action="complete step",
                observed_action="client_ack",
                details={"scenario": IRCTC_SCENARIO},
            )
        if step_events:
            return VerificationResult(
                step_id=request.step_id,
                status=VerificationStatus.PASSED,
                message="User action recorded for this step.",
                expected_action="user_action",
                observed_action=step_events[-1].get("type", "action"),
                details={"scenario": IRCTC_SCENARIO},
            )
        return VerificationResult(
            step_id=request.step_id,
            status=VerificationStatus.FAILED,
            message="Complete the step action before verifying.",
            expected_action="user_action on current IRCTC screen",
            observed_action="none",
            details={"scenario": IRCTC_SCENARIO},
        )
