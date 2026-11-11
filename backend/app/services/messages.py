"""User-facing copy for every failure Swify can hit.

Internal reasons (`no_confident_match`, `accessibility_denied`) never reach the user.
Each message says what happened, why it matters, and what to do next — the previous UI
surfaced strings like `target=null` and `verification_timeout` directly.
"""

from __future__ import annotations

from app.domain.observation import AxAvailability, Observation
from app.domain.plan import VerificationSpec
from app.verification.engine import VerificationOutcome


def grounding_failure_message(reason: str, observation: Observation) -> str:
    """Why no target was found, phrased as something the user can fix."""
    availability = observation.ax.availability

    if availability == AxAvailability.PERMISSION_DENIED:
        return (
            "I need Accessibility access to find controls on screen. "
            "Turn on Swify in System Settings → Privacy & Security → Accessibility."
        )

    if availability == AxAvailability.NO_FRONTMOST_WINDOW:
        return (
            "I can't see an app window to work with. "
            "Click the app you want help with, then try again."
        )

    app = observation.ax.app_name

    if reason == "accessibility_unavailable":
        return (
            f"{app or 'That app'} isn't telling me what's on screen. "
            "Try clicking its window first, then ask me again."
        )

    if reason in {"no_confident_match", "no_candidates"}:
        where = f"in {app}" if app else "on screen"
        return (
            f"I couldn't find that control {where}. "
            "Make sure the window is fully visible and not covered, then try again."
        )

    return (
        "I couldn't work out where to point. "
        "Bring the app you want help with to the front and try again."
    )


def step_mismatch_message(spec: VerificationSpec, outcome: VerificationOutcome) -> str:
    """Copy when the user did something wrong but the lesson can continue."""
    if spec.mismatch_hint:
        return spec.mismatch_hint
    expected = spec.expected_value
    if expected:
        return (
            f"That doesn't match what I asked for. "
            f"Try again with “{expected}”."
        )
    return "That wasn't quite right for this step. Try again."


def verification_failure_message(evidence: list[str]) -> str:
    """Why a step could not be checked at all (distinct from 'not done yet')."""
    if "accessibility_denied" in evidence:
        return (
            "I lost Accessibility access, so I can't tell when you've finished a step. "
            "Re-enable Swify in System Settings → Privacy & Security → Accessibility."
        )
    if "no_target_query" in evidence:
        return "Something went wrong setting up this step. Start the lesson again."
    return (
        "I can't confirm that step right now. "
        "Keep the app visible and try the lesson again."
    )


#: Capture outcomes reported by the desktop client.
CAPTURE_MESSAGES = {
    "permission_not_requested": (
        "Swify needs permission to read the screen for this app. "
        "Allow Screen Recording when macOS asks."
    ),
    "permission_denied": (
        "Screen Recording is turned off for Swify. "
        "Enable it in System Settings → Privacy & Security → Screen Recording, "
        "then quit and reopen Swify."
    ),
    "no_display": "I couldn't find a display to read. Reconnect your monitor and try again.",
    "failed": "Reading the screen didn't work that time. Try again in a moment.",
}


def capture_failure_message(status: str) -> str:
    return CAPTURE_MESSAGES.get(
        status,
        "Reading the screen didn't work that time. Try again in a moment.",
    )
