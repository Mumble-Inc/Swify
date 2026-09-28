"""Step verification from deterministic Accessibility evidence.

Each step is checked against *its own* requirement. Focusing the address bar is proved
by the address bar holding focus — not by Google having loaded, and not by the user
pressing a key to say they are done.

The previous implementation passed a step when `user_confirmed_step` was true or when
any click event existed for it. The client sent both on every attempt, so verification
could not fail. Nothing here consults client assertions about success; the client only
reports what it observed, and this module decides.

`PENDING` is distinct from `FAILED`. "You have not done it yet" is the normal state
while waiting for a user and must not re-issue guidance or count as an error.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from app.domain.coordinates import is_within
from app.domain.observation import AxAvailability, Observation
from app.domain.plan import PlannedStep, VerificationKind
from app.grounding.engine import select_target
from app.schemas.common import TargetBounds


class Outcome(StrEnum):
    PASSED = "passed"
    #: The requirement is simply not met yet. Keep waiting.
    PENDING = "pending"
    #: The requirement cannot be evaluated (e.g. Accessibility was revoked).
    FAILED = "failed"


@dataclass
class VerificationOutcome:
    outcome: Outcome
    step_id: str
    observation_id: str
    #: Named signals that produced this result.
    evidence: list[str] = field(default_factory=list)
    #: Diagnostic detail. Mapped to user-facing copy upstream, never shown raw.
    detail: str = ""

    @property
    def passed(self) -> bool:
        return self.outcome == Outcome.PASSED


#: Fraction of the focused element that must sit inside the taught target for the two
#: to count as the same control. Apps often report a focus rect a few points different
#: from the element rect (focus rings, insets), so this is a containment test rather
#: than an equality test.
_SAME_CONTROL_OVERLAP = 0.5


def _same_control(focus_rect: TargetBounds, target: TargetBounds) -> bool:
    if focus_rect.width <= 0 or focus_rect.height <= 0:
        return False
    return is_within(
        focus_rect,
        x=target.x,
        y=target.y,
        width=target.width,
        height=target.height,
        min_fraction=_SAME_CONTROL_OVERLAP,
    )


def verify_step(
    step: PlannedStep,
    observation: Observation,
    *,
    taught_target: TargetBounds | None,
) -> VerificationOutcome:
    """Evaluate one step's requirement against one observation."""
    spec = step.verify
    ax = observation.ax
    focus = observation.focus

    def result(outcome: Outcome, evidence: list[str], detail: str = "") -> VerificationOutcome:
        return VerificationOutcome(
            outcome=outcome,
            step_id=step.id,
            observation_id=observation.observation_id,
            evidence=evidence,
            detail=detail,
        )

    # Accessibility is the only source of verification evidence, so losing it is a real
    # failure rather than a pending state — waiting would never resolve.
    availability = focus.availability if focus else ax.availability
    if availability == AxAvailability.PERMISSION_DENIED:
        return result(Outcome.FAILED, ["accessibility_denied"], "accessibility permission denied")

    if spec.kind == VerificationKind.TARGET_FOCUSED:
        if focus is None or focus.availability != AxAvailability.OK:
            return result(Outcome.PENDING, ["no_focus_reading"])
        query = step.target
        focus_text = focus.searchable_text()
        role_ok = bool(query and focus.role in set(query.roles))
        # `text_none` must disqualify here exactly as it does in grounding. Without
        # it, Safari's "smart search field" satisfied a step targeting a *page* search
        # box, because both queries accept AXTextField and match on "search".
        excluded = bool(
            query
            and query.text_none
            and any(n in focus_text for n in query.text_none if n)
        )
        text_ok = bool(
            query
            and query.text_any
            and not excluded
            and any(n in focus_text for n in query.text_any if n)
        )
        if excluded:
            return result(
                Outcome.PENDING,
                ["focus_label_excluded"],
                f"focused {focus.label!r} is not this step's control",
            )
        rect_ok = bool(
            taught_target
            and _same_control(
                TargetBounds(
                    x=int(round(focus.x)),
                    y=int(round(focus.y)),
                    width=int(round(focus.width)),
                    height=int(round(focus.height)),
                ),
                taught_target,
            )
        )
        evidence = [
            name
            for name, ok in (
                ("focus_role_match", role_ok),
                ("focus_label_match", text_ok),
                ("focus_rect_match", rect_ok),
            )
            if ok
        ]
        # Geometry alone is ambiguous (overlapping controls) and a role alone is too
        # weak (any text field). Require the right kind of control in the right place,
        # or the right kind with the right label.
        if role_ok and (rect_ok or text_ok):
            return result(Outcome.PASSED, evidence)
        return result(Outcome.PENDING, evidence, f"focused role={focus.role!r}")

    if spec.kind == VerificationKind.FOCUS_VALUE_CONTAINS:
        if focus is None or focus.availability != AxAvailability.OK:
            return result(Outcome.PENDING, ["no_focus_reading"])
        value = focus.value.lower()
        hit = next((n for n in spec.expected if n and n in value), None)
        if hit:
            return result(Outcome.PASSED, ["focus_value_match"], f"matched {hit!r}")
        return result(Outcome.PENDING, ["focus_value_present" if value else "focus_value_empty"])

    if spec.kind == VerificationKind.FOCUS_VALUE_PRESENT:
        if focus is None or focus.availability != AxAvailability.OK:
            return result(Outcome.PENDING, ["no_focus_reading"])
        if focus.value.strip():
            return result(Outcome.PASSED, ["focus_value_present"])
        return result(Outcome.PENDING, ["focus_value_empty"])

    if spec.kind == VerificationKind.WINDOW_TITLE_CONTAINS:
        title = (focus.window_title if focus else ax.window_title).lower()
        if not title:
            return result(Outcome.PENDING, ["no_window_title"])
        hit = next((n for n in spec.expected if n and n in title), None)
        if hit:
            return result(Outcome.PASSED, ["window_title_match"], f"matched {hit!r}")
        return result(Outcome.PENDING, ["window_title_mismatch"], f"title={title[:60]!r}")

    if spec.kind == VerificationKind.TARGET_PRESENT:
        if step.target is None:
            return result(Outcome.FAILED, ["no_target_query"], "TARGET_PRESENT needs a target")
        grounded = select_target(observation, step.target)
        if grounded.found:
            return result(Outcome.PASSED, ["target_present"], grounded.label)
        return result(Outcome.PENDING, ["target_absent"], grounded.reason)

    if spec.kind == VerificationKind.APP_FRONTMOST:
        app = (focus.app_name if focus else ax.app_name).lower()
        if not app:
            return result(Outcome.PENDING, ["no_frontmost_app"])
        hit = next((n for n in spec.expected if n and n in app), None)
        if hit:
            return result(Outcome.PASSED, ["app_frontmost"], app)
        return result(Outcome.PENDING, ["app_not_frontmost"], f"frontmost={app!r}")

    return result(Outcome.FAILED, ["unknown_verification_kind"], spec.kind)
