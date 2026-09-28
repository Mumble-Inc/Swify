"""Step semantics constrain which UI targets are valid."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from app.ai.deterministic.google_search import NAV_ENTER_GOOGLE, NAV_OPEN_ADDRESS


class TargetSemantic(str, Enum):
    BROWSER_ADDRESS_FIELD = "browser_address_field"
    BROWSER_ADDRESS_OR_NAV_STATE = "browser_address_or_nav_state"
    SEARCH_BOX = "search_box"
    GENERIC_CLICK = "generic_click"
    GENERIC_TYPE = "generic_type"
    INFORMATIONAL = "informational"


@dataclass(frozen=True)
class StepSemantics:
    step_id: str
    semantic: TargetSemantic
    allowed_roles: frozenset[str]
    rejected_roles: frozenset[str] = field(default_factory=frozenset)
    min_score: float = 0.55


def semantics_for_step(step_id: str) -> StepSemantics:
    if step_id == NAV_OPEN_ADDRESS:
        return StepSemantics(
            step_id=step_id,
            semantic=TargetSemantic.BROWSER_ADDRESS_FIELD,
            allowed_roles=frozenset(
                {"address_bar", "text_field", "search_box", "url_field"}
            ),
            rejected_roles=frozenset(
                {"button", "icon", "tab", "link", "toolbar", "unknown"}
            ),
            min_score=0.58,
        )
    if step_id == NAV_ENTER_GOOGLE:
        return StepSemantics(
            step_id=step_id,
            semantic=TargetSemantic.BROWSER_ADDRESS_FIELD,
            allowed_roles=frozenset(
                {"address_bar", "text_field", "search_box", "url_field"}
            ),
            rejected_roles=frozenset({"button", "icon", "tab"}),
            min_score=0.52,
        )
    if step_id == "step-1":
        return StepSemantics(
            step_id=step_id,
            semantic=TargetSemantic.SEARCH_BOX,
            allowed_roles=frozenset({"search_box", "text_field", "text"}),
            min_score=0.45,
        )
    return StepSemantics(
        step_id=step_id,
        semantic=TargetSemantic.GENERIC_CLICK,
        allowed_roles=frozenset(),
        min_score=0.35,
    )
