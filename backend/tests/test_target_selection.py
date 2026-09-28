"""Semantic target selection for Safari address bar."""

from app.ai.target_selection import (
    TargetSemantic,
    _element_to_candidate,
    _safari_address_geometry_score,
    semantics_for_step,
)
from app.schemas.common import StepStatus, TaskStep


def _step(step_id: str) -> TaskStep:
    return TaskStep(
        id=step_id,
        index=0,
        title="t",
        description="d",
        status=StepStatus.ACTIVE,
    )


def test_semantic_nav_open_is_browser_address_field():
    assert semantics_for_step("nav-open-address").semantic == TargetSemantic.BROWSER_ADDRESS_FIELD


def test_centered_address_field_scores_higher_than_left_icon():
    w, h = 2940, 1912
    center = {"x": 820, "y": 88, "width": 520, "height": 36}
    left_icon = {"x": 120, "y": 86, "width": 44, "height": 40}
    cs, _, cn = _safari_address_geometry_score(center, image_width=w, image_height=h)
    ls, _, ln = _safari_address_geometry_score(left_icon, image_width=w, image_height=h)
    assert cs > ls
    assert "left_nav_cluster" in ln or "small_left_icon" in ln


def test_left_icon_candidate_rejected_for_nav_open():
    w, h = 2940, 1912
    cand = _element_to_candidate(
        {
            "role": "text_field",
            "label": "sidebar",
            "bounds": {"x": 100, "y": 85, "width": 48, "height": 38},
            "confidence": 0.9,
        },
        source="vlm",
        image_width=w,
        image_height=h,
        step_sem=semantics_for_step("nav-open-address"),
    )
    assert cand is not None
    assert cand.rejected is True


def test_wide_toolbar_strip_penalized():
    w, h = 2940, 1912
    wide = {"x": 200, "y": 90, "width": 1800, "height": 40}
    score, _, neg = _safari_address_geometry_score(wide, image_width=w, image_height=h)
    assert "giant_toolbar_strip" in neg
    assert score < 0.3


def test_ax_beats_generic_left_rectangle():
    w, h = 2940, 1912
    ax = _element_to_candidate(
        {
            "role": "text_field",
            "label": "Address",
            "bounds": {"x": 780, "y": 84, "width": 540, "height": 34},
            "confidence": 0.92,
        },
        source="macos_accessibility",
        image_width=w,
        image_height=h,
        step_sem=semantics_for_step("nav-open-address"),
    )
    cv = _element_to_candidate(
        {
            "role": "text_field",
            "label": "control",
            "bounds": {"x": 110, "y": 84, "width": 50, "height": 36},
            "confidence": 0.85,
        },
        source="content_run_cluster",
        image_width=w,
        image_height=h,
        step_sem=semantics_for_step("nav-open-address"),
    )
    assert ax and cv
    assert ax.score > cv.score
    assert not ax.rejected
