"""Deterministic stub AI components for local development."""

from __future__ import annotations

from uuid import uuid4

from app.ai.protocols import GuidanceGenerator, ScreenUnderstanding, TaskPlanner, Verifier
from app.schemas.common import (
    GroundedTarget,
    GuidanceAction,
    GuidanceInstruction,
    StepStatus,
    TargetBounds,
    TaskStep,
    VerificationRequest,
    VerificationResult,
    VerificationStatus,
)


class StubScreenUnderstanding:
    async def analyze_frame(self, image_ref: str, context: dict) -> dict:
        return {
            "elements": [
                {
                    "role": "search_box",
                    "label": "Search",
                    "bounds": {"x": 420, "y": 310, "width": 180, "height": 45},
                    "confidence": 0.9,
                }
            ],
            "image_ref": image_ref,
            "stub": True,
        }


class StubTaskPlanner:
    async def plan_steps(self, goal: str, **kwargs: object) -> list[TaskStep]:
        goal_lower = goal.lower()
        if "google" in goal_lower or "search" in goal_lower:
            return [
                TaskStep(
                    id="step-1",
                    index=0,
                    title="Focus the search field",
                    description="Guide the user to the search input.",
                    status=StepStatus.PENDING,
                ),
                TaskStep(
                    id="step-2",
                    index=1,
                    title="Submit the search",
                    description="Guide the user to run the search.",
                    status=StepStatus.PENDING,
                ),
            ]
        return [
            TaskStep(
                id="step-1",
                index=0,
                title="Complete the first action",
                description=f"Work toward: {goal}",
                status=StepStatus.PENDING,
            ),
        ]


class StubGuidanceGenerator:
    async def generate_guidance(
        self,
        step: TaskStep,
        understanding: dict | None,
        grounded: GroundedTarget | None = None,
    ) -> GuidanceInstruction:
        bounds = None
        if grounded and grounded.bounds:
            bounds = grounded.bounds
        elif understanding and understanding.get("elements"):
            el = understanding["elements"][0]
            b = el.get("bounds", {})
            if b:
                bounds = TargetBounds(
                    x=int(b.get("x", 0)),
                    y=int(b.get("y", 0)),
                    width=int(b.get("width", 0)),
                    height=int(b.get("height", 0)),
                )
        action = GuidanceAction.TYPE if "search" in step.title.lower() else GuidanceAction.CLICK
        instruction = step.description or step.title
        return GuidanceInstruction(
            step_id=step.id,
            instruction=instruction,
            target=bounds,
            target_description=grounded.description if grounded else step.title,
            action=action,
            wait_for="user_action",
            coordinate_space="virtual_screen_primary",
        )


class StubVerifier:
    async def verify(
        self,
        request: VerificationRequest,
        understanding: dict | None,
    ) -> VerificationResult:
        passed = request.context.get("simulate_failure") is not True
        return VerificationResult(
            step_id=request.step_id,
            status=VerificationStatus.PASSED if passed else VerificationStatus.FAILED,
            message="Stub verification passed." if passed else "Stub verification failed.",
            details={"stub": True, "understanding_present": understanding is not None},
        )


def default_ai_bundle() -> tuple[ScreenUnderstanding, TaskPlanner, GuidanceGenerator, Verifier]:
    from app.ai.router import default_ai_bundle as compose

    bundle = compose()
    return bundle.screen, bundle.planner, bundle.guidance, bundle.verifier


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:12]}"
