"""Deterministic tutoring scenario: \"Show me how to search Google.\""""

from __future__ import annotations

from app.ai.scenario_ids import GOOGLE_SEARCH_SCENARIO


def is_google_search_demo(goal: str) -> bool:
    lowered = goal.lower()
    return "google" in lowered and "search" in lowered
from app.schemas.common import (
    GroundedTarget,
    GuidanceAction,
    GuidanceInstruction,
    StepStatus,
    TargetBounds,
    TaskStep,
    UserActionType,
    VerificationRequest,
    VerificationResult,
    VerificationStatus,
)

SEARCH_BOX_BOUNDS = TargetBounds(x=420, y=310, width=180, height=45)
SEARCH_BUTTON_BOUNDS = TargetBounds(x=620, y=310, width=100, height=45)


def google_search_steps() -> list[TaskStep]:
    return [
        TaskStep(
            id="step-1",
            index=0,
            title="Focus the Google search box",
            description="Click the search field on the Google homepage.",
            status=StepStatus.PENDING,
        ),
        TaskStep(
            id="step-2",
            index=1,
            title="Run the search",
            description="Press Enter or click Google Search after typing your query.",
            status=StepStatus.PENDING,
        ),
    ]


class GoogleSearchScreenUnderstanding:
    async def analyze_frame(self, image_ref: str, context: dict) -> dict:
        step_id = context.get("step_id", "step-1")
        if step_id == "step-2":
            return {
                "elements": [
                    {
                        "role": "search_button",
                        "label": "Google Search",
                        "bounds": SEARCH_BUTTON_BOUNDS.model_dump(),
                        "confidence": 0.95,
                    }
                ],
                "image_ref": image_ref,
                "scenario": "google_search",
                "stub": False,
            }
        return {
            "elements": [
                {
                    "role": "search_box",
                    "label": "Search",
                    "bounds": SEARCH_BOX_BOUNDS.model_dump(),
                    "confidence": 0.95,
                }
            ],
            "image_ref": image_ref,
            "scenario": "google_search",
            "stub": False,
        }


class GoogleSearchTaskPlanner:
    async def plan_steps(self, goal: str) -> list[TaskStep]:
        if is_google_search_demo(goal):
            return google_search_steps()
        return [
            TaskStep(
                id="step-1",
                index=0,
                title="Complete the first action",
                description=f"Work toward: {goal}",
                status=StepStatus.PENDING,
            ),
        ]


class GoogleSearchGuidanceGenerator:
    async def generate_guidance(
        self,
        step: TaskStep,
        understanding: dict | None,
        grounded: GroundedTarget | None = None,
    ) -> GuidanceInstruction:
        bounds = SEARCH_BOX_BOUNDS
        action = GuidanceAction.CLICK
        instruction = step.description or step.title

        if understanding and understanding.get("elements"):
            el = understanding["elements"][0]
            b = el.get("bounds", {})
            bounds = TargetBounds(
                x=int(b.get("x", bounds.x)),
                y=int(b.get("y", bounds.y)),
                width=int(b.get("width", bounds.width)),
                height=int(b.get("height", bounds.height)),
            )
            role = el.get("role", "")
            if role == "search_button":
                action = GuidanceAction.CLICK
                instruction = "Click the Google Search button"
            elif role == "search_box":
                action = GuidanceAction.CLICK
                instruction = "Click the Google search box"

        if step.id == "step-1":
            instruction = "Click the Google search box"
            action = GuidanceAction.CLICK
        elif step.id == "step-2":
            instruction = "Press Enter or click Google Search to run your query"
            action = GuidanceAction.CLICK
            if understanding and understanding.get("elements"):
                if understanding["elements"][0].get("role") == "search_button":
                    bounds = SEARCH_BUTTON_BOUNDS

        if grounded and grounded.bounds:
            bounds = grounded.bounds
            if grounded.description:
                instruction = instruction or grounded.description
        return GuidanceInstruction(
            step_id=step.id,
            instruction=instruction,
            target=bounds,
            target_description=grounded.description if grounded else step.title,
            action=action,
            wait_for="user_action",
            coordinate_space="virtual_screen_primary",
        )


def _events_for_step(events: list[dict], step_id: str) -> list[dict]:
    return [event for event in events if event.get("step_id") == step_id]


class GoogleSearchVerifier:
    async def verify(
        self,
        request: VerificationRequest,
        understanding: dict | None,
    ) -> VerificationResult:
        if request.context.get("scenario") != GOOGLE_SEARCH_SCENARIO:
            return VerificationResult(
                step_id=request.step_id,
                status=VerificationStatus.INCONCLUSIVE,
                message="Google search verifier requires scenario google_search in context.",
                details={"scenario": request.context.get("scenario")},
            )

        if request.context.get("simulate_failure") is True:
            return VerificationResult(
                step_id=request.step_id,
                status=VerificationStatus.FAILED,
                message="Verification failed (simulate_failure).",
                details={"scenario": GOOGLE_SEARCH_SCENARIO},
            )

        raw_events: list[dict] = request.context.get("events") or []
        step_events = _events_for_step(raw_events, request.step_id)

        if request.step_id == "step-1":
            ok = _step_one_satisfied(step_events, request.context)
            return VerificationResult(
                step_id=request.step_id,
                status=VerificationStatus.PASSED if ok else VerificationStatus.FAILED,
                message=(
                    "Search box interaction detected."
                    if ok
                    else "Click or type in the search box before verifying step 1."
                ),
                expected_action="click or type in search box",
                observed_action=_describe_events(step_events),
                details={
                    "scenario": GOOGLE_SEARCH_SCENARIO,
                    "event_count": len(step_events),
                    "understanding_present": understanding is not None,
                },
            )

        if request.step_id == "step-2":
            ok = _step_two_satisfied(step_events, request.context)
            return VerificationResult(
                step_id=request.step_id,
                status=VerificationStatus.PASSED if ok else VerificationStatus.FAILED,
                message=(
                    "Search submission detected."
                    if ok
                    else "Press Enter or click Google Search before verifying step 2."
                ),
                expected_action="press Enter or submit search",
                observed_action=_describe_events(step_events),
                details={
                    "scenario": GOOGLE_SEARCH_SCENARIO,
                    "event_count": len(step_events),
                    "understanding_present": understanding is not None,
                },
            )

        return VerificationResult(
            step_id=request.step_id,
            status=VerificationStatus.FAILED,
            message=f"Unknown step for Google search scenario: {request.step_id}",
            details={"scenario": GOOGLE_SEARCH_SCENARIO},
        )


def _describe_events(step_events: list[dict]) -> str:
    if not step_events:
        return "none"
    last = step_events[-1]
    return str(last.get("type", "action"))


def _step_one_satisfied(step_events: list[dict], context: dict) -> bool:
    if context.get("search_box_focused") is True:
        return True
    for event in step_events:
        action_type = event.get("type", "")
        if action_type in {UserActionType.CLICK.value, UserActionType.TYPE.value, "click", "type"}:
            return True
    return False


def _step_two_satisfied(step_events: list[dict], context: dict) -> bool:
    if context.get("search_submitted") is True:
        return True
    for event in step_events:
        payload = event.get("payload") or {}
        if payload.get("action") == "submit_search":
            return True
        action_type = event.get("type", "")
        if action_type in {UserActionType.KEY.value, "key"}:
            if payload.get("key") in {"Enter", "Return"}:
                return True
    return False
