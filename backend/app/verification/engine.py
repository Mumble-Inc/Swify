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
from app.domain.plan import PlannedStep, ValueMatchMode, VerificationKind
from app.grounding.engine import select_target
from app.planning import browser
from app.planning.state import page_signals
from app.schemas.common import TargetBounds
from app.verification.search_state import observed_search_query, on_search_results_page
from app.verification.value_match import clearly_differs, value_matches


class Outcome(StrEnum):
    PASSED = "passed"
    #: The requirement is simply not met yet. Keep waiting.
    PENDING = "pending"
    #: Observed state conflicts with what this step asked for; stay on the step.
    MISMATCH = "mismatch"
    #: Signals disagree or are incomplete; do not advance or fail the task.
    UNCERTAIN = "uncertain"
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


def _observed_value(
    step: PlannedStep,
    observation: Observation,
    *,
    taught_target: TargetBounds | None,
) -> str:
    focus = observation.focus
    if focus and focus.availability == AxAvailability.OK and focus.value.strip():
        if taught_target is None:
            return focus.value.strip()
        rect = TargetBounds(
            x=int(round(focus.x)),
            y=int(round(focus.y)),
            width=int(round(focus.width)),
            height=int(round(focus.height)),
        )
        if _same_control(rect, taught_target):
            return focus.value.strip()
    if taught_target is not None:
        for element in observation.ax.elements:
            if element.bounds == taught_target and element.value.strip():
                return element.value.strip()
    if step.target is not None:
        grounded = select_target(observation, step.target)
        if grounded.found:
            for element in observation.ax.elements:
                if element.bounds == grounded.target and element.value.strip():
                    return element.value.strip()
    return ""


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
        if spec.expected_value:
            mode = spec.value_match
            if value_matches(spec.expected_value, focus.value, mode):
                return result(
                    Outcome.PASSED,
                    ["focus_value_match"],
                    f"matched expected {spec.expected_value!r}",
                )
            if clearly_differs(spec.expected_value, focus.value):
                return result(
                    Outcome.MISMATCH,
                    ["focus_value_mismatch"],
                    f"expected {spec.expected_value!r}, observed {focus.value!r}",
                )
            return result(Outcome.PENDING, ["focus_value_empty" if not value else "focus_value_mismatch"])
        hit = next((n for n in spec.expected if n and n in value), None)
        if hit:
            return result(Outcome.PASSED, ["focus_value_match"], f"matched {hit!r}")
        return result(Outcome.PENDING, ["focus_value_present" if value else "focus_value_empty"])

    if spec.kind == VerificationKind.REQUESTED_VALUE:
        expected = spec.expected_value
        if not expected:
            return result(Outcome.FAILED, ["no_expected_value"], "REQUESTED_VALUE needs expected_value")
        observed = _observed_value(step, observation, taught_target=taught_target)
        if not observed:
            return result(Outcome.PENDING, ["focus_value_empty"])
        if value_matches(expected, observed, spec.value_match):
            return result(Outcome.PASSED, ["requested_value_match"], observed)
        if clearly_differs(expected, observed):
            return result(
                Outcome.MISMATCH,
                ["requested_value_mismatch"],
                f"expected {expected!r}, observed {observed!r}",
            )
        return result(Outcome.PENDING, ["requested_value_mismatch"])

    if spec.kind == VerificationKind.SEARCH_QUERY_SUBMITTED:
        if not on_search_results_page(observation):
            return result(Outcome.PENDING, ["not_on_search_results"])
        observed = observed_search_query(observation)
        expected = spec.expected_value
        mode = spec.value_match
        if mode == ValueMatchMode.UNCONSTRAINED or not expected:
            if observed.strip():
                return result(Outcome.PASSED, ["search_query_unconstrained"], observed)
            return result(Outcome.UNCERTAIN, ["search_results_without_query"])
        if not observed.strip():
            return result(Outcome.UNCERTAIN, ["search_results_without_query"])
        if value_matches(expected, observed, mode):
            return result(
                Outcome.PASSED,
                ["search_query_match"],
                f"query={observed!r}",
            )
        if clearly_differs(expected, observed):
            return result(
                Outcome.MISMATCH,
                ["search_query_mismatch"],
                f"expected {expected!r}, observed {observed!r}",
            )
        return result(Outcome.PENDING, ["search_query_mismatch"])

    if spec.kind == VerificationKind.FOCUS_VALUE_PRESENT:
        if focus is None or focus.availability != AxAvailability.OK:
            return result(Outcome.PENDING, ["no_focus_reading"])
        if focus.value.strip():
            return result(Outcome.PASSED, ["focus_value_present"])
        return result(Outcome.PENDING, ["focus_value_empty"])

    if spec.kind == VerificationKind.URL_HOST_MATCH:
        url = browser.current_url(observation).lower()
        if not url:
            return result(Outcome.PENDING, ["no_url_reading"])
        hit = next((n for n in spec.expected if n and n in url), None)
        if hit:
            return result(Outcome.PASSED, ["url_host_match"], hit)
        return result(Outcome.PENDING, ["url_host_mismatch"], url[:80])

    if spec.kind == VerificationKind.PAGE_SIGNAL:
        needles = tuple(n.lower() for n in spec.expected if n)
        if not needles:
            return result(Outcome.FAILED, ["no_page_signals"], "PAGE_SIGNAL needs expected")
        if page_signals(observation, needles):
            return result(Outcome.PASSED, ["page_signal_match"])
        return result(Outcome.PENDING, ["page_signal_absent"])

    if spec.kind == VerificationKind.WINDOW_TITLE_CONTAINS:
        title = browser.window_title(observation).lower()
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
