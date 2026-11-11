"""Declarative step specifications.

A step says *what kind of control* the user needs and *what evidence proves* they used
it. It never says where that control is. Position comes from the live observation, so
the same plan works on any window size, any display, and in Safari or Chrome alike.

This is what replaces the previous scenario modules, which encoded literal rectangles
such as `ADDRESS_BAR_BOUNDS = (x=280, y=48, w=520, h=36)` and matched steps by
hardcoded ids like `"step-1"`.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field, field_validator

from app.domain.goal import ParsedGoal
from app.schemas.common import GuidanceAction


class StepCapability(StrEnum):
    """What the user is being taught to do — not automation."""

    FOCUS_CONTROL = "focus_control"
    ENTER_VALUE = "enter_value"
    NAVIGATE = "navigate"
    SUBMIT = "submit"
    VERIFY_GOAL = "verify_goal"
    OBSERVE = "observe"


class Region(StrEnum):
    """Where in the frontmost window a control is expected to live.

    Derived from the Accessibility tree, not from pixel bands: `CHROME` means "outside
    any AXWebArea" and `CONTENT` means "inside one". That distinction is what separates
    a browser's address bar from a search box on the page, without knowing either
    application's layout.
    """

    CHROME = "chrome"
    CONTENT = "content"
    ANY = "any"


class TargetQuery(BaseModel):
    """How to recognise the control for a step."""

    #: Stable name for logs and diagnostics, e.g. `browser_address_field`.
    semantic: str
    #: Accessibility roles that qualify. Required — see `require_roles`.
    roles: list[str]
    #: Lowercase substrings; matching any one is positive evidence.
    text_any: list[str] = Field(default_factory=list)
    #: Lowercase substrings that disqualify a candidate outright.
    text_none: list[str] = Field(default_factory=list)
    region: Region = Region.ANY
    #: Plain-language description for the VLM when Accessibility is unavailable.
    vlm_hint: str = ""
    #: Prefer the shallowest match. True for app chrome, where the outermost control
    #: with a matching role is the real one and deeper matches are its internals.
    prefer_shallow: bool = False

    @field_validator("roles")
    @classmethod
    def require_roles(cls, value: list[str]) -> list[str]:
        """A target must constrain the kind of control it wants.

        Scoring requires a role match plus a label or region match to reach the
        confidence bar, so a query with no roles could never produce a target. Failing
        here makes that a visible spec error instead of a silent "not found".
        """
        if not value:
            raise ValueError("TargetQuery.roles must name at least one role")
        return value


class ValueMatchMode(StrEnum):
    """How strictly an `expected_value` must match what was observed."""

    #: Any non-empty value is acceptable (planner must opt in explicitly).
    UNCONSTRAINED = "unconstrained"
    #: Normalized string equality.
    EXACT = "exact"
    #: Same intent; wording may differ (e.g. reordering, singular/plural).
    SEMANTIC = "semantic"


class VerificationKind(StrEnum):
    """The evidence that proves a step is done.

    Ordered cheapest-first. Everything here is a deterministic Accessibility read;
    no VLM call verifies a step.
    """

    #: The step's own target now holds keyboard focus.
    TARGET_FOCUSED = "target_focused"
    #: The focused element's value contains one of `expected`. Proves typing.
    FOCUS_VALUE_CONTAINS = "focus_value_contains"
    #: The focused element holds any text. Proves typing when the content is the
    #: user's own and so cannot be predicted.
    FOCUS_VALUE_PRESENT = "focus_value_present"
    #: Focus (or AX) value must match `expected_value` per `value_match`.
    REQUESTED_VALUE = "requested_value"
    #: Search was submitted and results correspond to `expected_value`.
    SEARCH_QUERY_SUBMITTED = "search_query_submitted"
    #: Address bar URL host matches one of `expected` host fragments.
    URL_HOST_MATCH = "url_host_match"
    #: Page title or AX labels contain one of `expected` signals.
    PAGE_SIGNAL = "page_signal"
    #: The window title contains one of `expected`. Proves navigation.
    WINDOW_TITLE_CONTAINS = "window_title_contains"
    #: A control matching `target` exists on screen. Proves a page/state arrived.
    TARGET_PRESENT = "target_present"
    #: The named application is frontmost.
    APP_FRONTMOST = "app_frontmost"


class VerificationSpec(BaseModel):
    kind: VerificationKind
    #: Lowercase substrings; semantics depend on `kind`.
    expected: list[str] = Field(default_factory=list)
    #: Primary value the user was asked to enter or search for.
    expected_value: str = ""
    value_match: ValueMatchMode = ValueMatchMode.SEMANTIC
    #: Shown when the step is still outstanding. Must be actionable, never a status code.
    pending_hint: str = ""
    #: Shown when the user did something recoverably wrong (wrong query, wrong field text).
    mismatch_hint: str = ""


class PlannedStep(BaseModel):
    id: str
    index: int
    title: str
    instruction: str
    action: GuidanceAction = GuidanceAction.CLICK
    capability: StepCapability | None = None
    #: `None` for steps that observe rather than point at something.
    target: TargetQuery | None = None
    verify: VerificationSpec


class Plan(BaseModel):
    """An ordered set of steps plus the intent they serve."""

    intent: str
    summary: str
    #: Original user goal; used for completion semantics, not re-parsed from copy.
    goal: str = ""
    parsed_goal: ParsedGoal | None = None
    success_condition: str = ""
    goal_already_satisfied: bool = False
    steps: list[PlannedStep]
