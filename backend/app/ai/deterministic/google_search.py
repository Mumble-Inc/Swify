"""Deterministic tutoring scenario: \"Show me how to search Google.\""""

from __future__ import annotations

from app.ai.deterministic.google_page_state import GOOGLE_HOME, NOT_GOOGLE, detect_page_state
from app.ai.scenario_ids import GOOGLE_SEARCH_SCENARIO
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

NAV_OPEN_ADDRESS = "nav-open-address"
NAV_ENTER_GOOGLE = "nav-enter-google"
VERIFY_GOOGLE = "verify-google"


def is_google_search_demo(goal: str) -> bool:
    lowered = goal.lower()
    return "google" in lowered and "search" in lowered


SEARCH_BOX_BOUNDS = TargetBounds(x=420, y=310, width=180, height=45)
SEARCH_BUTTON_BOUNDS = TargetBounds(x=620, y=310, width=100, height=45)
ADDRESS_BAR_BOUNDS = TargetBounds(x=280, y=48, width=520, height=36)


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


def google_search_nav_steps() -> list[TaskStep]:
    """Open Google from another site, then run a search."""
    return [
        TaskStep(
            id=NAV_OPEN_ADDRESS,
            index=0,
            title="Open Safari's address bar",
            description="Click the address or search field at the top of Safari.",
            status=StepStatus.PENDING,
        ),
        TaskStep(
            id=NAV_ENTER_GOOGLE,
            index=1,
            title="Go to Google",
            description="Type google.com and press Enter.",
            status=StepStatus.PENDING,
        ),
        TaskStep(
            id=VERIFY_GOOGLE,
            index=2,
            title="Confirm Google is open",
            description="Make sure the Google search homepage is visible.",
            status=StepStatus.PENDING,
        ),
        TaskStep(
            id="step-1",
            index=3,
            title="Focus the Google search box",
            description="Click the search field on the Google homepage.",
            status=StepStatus.PENDING,
        ),
        TaskStep(
            id="step-2",
            index=4,
            title="Run the search",
            description="Press Enter or click Google Search after typing your query.",
            status=StepStatus.PENDING,
        ),
    ]


class GoogleSearchFallbackScreenUnderstanding:
    """Deterministic fallback when no screenshot is available (demo / regression)."""

    async def analyze_frame(self, image_ref: str, context: dict) -> dict:
        step_id = context.get("step_id", "step-1")
        if step_id in {NAV_OPEN_ADDRESS, NAV_ENTER_GOOGLE}:
            return {
                "elements": [
                    {
                        "role": "address_bar",
                        "label": "Search or enter website name",
                        "bounds": ADDRESS_BAR_BOUNDS.model_dump(),
                        "confidence": 0.95,
                    }
                ],
                "image_ref": image_ref,
                "scenario": "google_search",
                "source": "deterministic_fallback",
                "stub": False,
            }
        if step_id == VERIFY_GOOGLE:
            return {
                "elements": [],
                "page": {"is_google_search_homepage": True, "summary": "Google homepage"},
                "image_ref": image_ref,
                "scenario": "google_search",
                "source": "deterministic_fallback",
                "stub": False,
            }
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
                "source": "deterministic_fallback",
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
            "source": "deterministic_fallback",
            "stub": False,
        }


# Backward-compatible alias for imports/tests
GoogleSearchScreenUnderstanding = GoogleSearchFallbackScreenUnderstanding


class GoogleSearchTaskPlanner:
    async def plan_steps(self, goal: str, **kwargs: object) -> list[TaskStep]:
        # This planner is only registered for the google_search scenario.
        page_state = kwargs.get("page_state", GOOGLE_HOME)
        if page_state == NOT_GOOGLE:
            return google_search_nav_steps()
        return google_search_steps()


class GoogleSearchGuidanceGenerator:
    async def generate_guidance(
        self,
        step: TaskStep,
        understanding: dict | None,
        grounded: GroundedTarget | None = None,
    ) -> GuidanceInstruction:
        from app.ai.guidance_common import guidance_from_grounded

        instruction = _instruction_for_step(step, understanding)

        if grounded and grounded.bounds:
            return guidance_from_grounded(
                step,
                grounded,
                instruction=instruction,
                fallback_action=GuidanceAction.CLICK,
            )

        return guidance_from_grounded(
            step,
            GroundedTarget(
                step_id=step.id,
                description=step.title,
                action=GuidanceAction.CLICK,
                bounds=None,
                confidence=0.0,
            ),
            instruction=instruction,
            fallback_action=GuidanceAction.CLICK,
        )


def _instruction_for_step(step: TaskStep, understanding: dict | None) -> str:
    from_vlm = bool(understanding and understanding.get("source") == "vlm")
    if step.id == NAV_OPEN_ADDRESS:
        if from_vlm:
            label = _visible_address_label(understanding)
            if label:
                return f"First, open Google. Click Safari's address bar ({label})."
        return "First, open Google. Click Safari's address bar (Search or enter website name)."
    if step.id == NAV_ENTER_GOOGLE:
        return "Type google.com in the address bar and press Enter."
    if step.id == VERIFY_GOOGLE:
        return "When Google's homepage is visible, verify this step to continue."
    if step.id == "step-1":
        if from_vlm:
            label = _visible_search_label(understanding)
            if label:
                return f"Click the Google search box ({label})."
        return "Click the Google search box"
    if step.id == "step-2":
        return "Press Enter or click Google Search to run your query"
    return step.description or step.title


def _visible_address_label(understanding: dict | None) -> str:
    if not understanding:
        return ""
    for el in understanding.get("elements") or []:
        if str(el.get("role", "")).lower() in {"address_bar", "text_field", "search_box"}:
            text = str(el.get("label") or el.get("text") or "").strip()
            if text:
                return text
    return ""


def _visible_search_label(understanding: dict | None) -> str:
    if not understanding:
        return ""
    for el in understanding.get("elements") or []:
        if str(el.get("role", "")).lower() == "search_box":
            text = str(el.get("label") or el.get("text") or "").strip()
            if text:
                return text
    return ""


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

        if request.step_id == NAV_OPEN_ADDRESS:
            ok, evidence = _nav_open_address_satisfied(step_events, request.context)
            return VerificationResult(
                step_id=request.step_id,
                status=VerificationStatus.PASSED if ok else VerificationStatus.FAILED,
                message=(
                    "Address bar interaction detected."
                    if ok
                    else "Click Safari's address bar to focus it, then continue."
                ),
                expected_action="focus Safari address or search field",
                observed_action=_describe_nav_open_observed(step_events, request.context),
                details={
                    "scenario": GOOGLE_SEARCH_SCENARIO,
                    "event_count": len(step_events),
                    "understanding_present": understanding is not None,
                    "evidence": evidence,
                    "expected_state": "address_field_focused_or_interacted",
                    "observed_state": evidence[0] if evidence else "no_signal",
                },
            )

        if request.step_id == NAV_ENTER_GOOGLE:
            ok = _nav_enter_google_satisfied(step_events, request.context, understanding)
            return VerificationResult(
                step_id=request.step_id,
                status=VerificationStatus.PASSED if ok else VerificationStatus.FAILED,
                message=(
                    "Navigation to Google detected."
                    if ok
                    else "Type google.com and press Enter before verifying."
                ),
                expected_action="type google.com and submit",
                observed_action=_describe_events(step_events),
                details={
                    "scenario": GOOGLE_SEARCH_SCENARIO,
                    "event_count": len(step_events),
                    "understanding_present": understanding is not None,
                },
            )

        if request.step_id == VERIFY_GOOGLE:
            page = detect_page_state(understanding)
            ok = page == GOOGLE_HOME or request.context.get("google_home_open") is True
            return VerificationResult(
                step_id=request.step_id,
                status=VerificationStatus.PASSED if ok else VerificationStatus.FAILED,
                message=(
                    "Google homepage detected on screen."
                    if ok
                    else "Google's search homepage is not visible yet. Open google.com first."
                ),
                expected_action="google search homepage visible",
                observed_action=page,
                details={
                    "scenario": GOOGLE_SEARCH_SCENARIO,
                    "page_state": page,
                    "understanding_present": understanding is not None,
                },
            )

        if request.step_id == "step-1":
            ok = _step_one_satisfied(step_events, request.context)
            return VerificationResult(
                step_id=request.step_id,
                status=VerificationStatus.PASSED if ok else VerificationStatus.FAILED,
                message=(
                    "Search box interaction detected."
                    if ok
                    else "Click or type in the Google search box before verifying step 1."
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


def _fresh_verification_frame(context: dict) -> bool:
    g_ref = str(context.get("guidance_frame_ref") or "").strip()
    v_ref = str(context.get("verification_frame_ref") or "").strip()
    if not v_ref:
        return False
    if g_ref and v_ref != g_ref:
        return True
    g_ts = context.get("guidance_frame_captured_at")
    v_ts = context.get("verification_frame_captured_at")
    if g_ts and v_ts and str(v_ts) > str(g_ts):
        return True
    return bool(v_ref and not g_ref)


def _nav_open_address_satisfied(
    step_events: list[dict],
    context: dict,
) -> tuple[bool, list[str]]:
    evidence: list[str] = []
    if context.get("address_bar_focused") is True:
        evidence.append("accessibility_focus")
    if any(
        event.get("type", "")
        in {UserActionType.CLICK.value, UserActionType.TYPE.value, "click", "type"}
        for event in step_events
    ):
        evidence.append("user_action_event")
    if context.get("user_confirmed_step") is True:
        evidence.append("user_confirmed_step")
    if _fresh_verification_frame(context):
        evidence.append("fresh_verification_frame")
    ok = (
        context.get("address_bar_focused") is True
        or any(e == "user_action_event" for e in evidence)
        or context.get("user_confirmed_step") is True
    )
    return ok, evidence


def _describe_nav_open_observed(step_events: list[dict], context: dict) -> str:
    if context.get("address_bar_focused") is True:
        return "address_bar_focused"
    if step_events:
        return _describe_events(step_events)
    if _fresh_verification_frame(context):
        return "fresh_screen_no_focus_signal"
    return "none"


def _address_bar_interaction(step_events: list[dict], context: dict) -> bool:
    if context.get("address_bar_focused") is True:
        return True
    for event in step_events:
        action_type = event.get("type", "")
        if action_type in {UserActionType.CLICK.value, UserActionType.TYPE.value, "click", "type"}:
            return True
    return False


def _nav_enter_google_satisfied(
    step_events: list[dict],
    context: dict,
    understanding: dict | None,
) -> bool:
    if context.get("google_navigation_submitted") is True:
        return True
    if detect_page_state(understanding) == GOOGLE_HOME:
        return True
    for event in step_events:
        payload = event.get("payload") or {}
        typed = str(payload.get("text") or payload.get("value") or "").lower()
        if "google.com" in typed or typed == "google":
            return True
        action_type = event.get("type", "")
        if action_type in {UserActionType.KEY.value, "key"}:
            if payload.get("key") in {"Enter", "Return"}:
                return True
    return False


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
