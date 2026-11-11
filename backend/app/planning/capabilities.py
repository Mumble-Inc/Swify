"""Reusable tutoring primitives — what the USER does, not automation."""

from __future__ import annotations

from app.domain.plan import (
    PlannedStep,
    TargetQuery,
    ValueMatchMode,
    VerificationKind,
    VerificationSpec,
)
from app.schemas.common import GuidanceAction


def focus_control(
    *,
    step_id: str,
    index: int,
    title: str,
    instruction: str,
    target: TargetQuery,
    pending_hint: str = "",
) -> PlannedStep:
    return PlannedStep(
        id=step_id,
        index=index,
        title=title,
        instruction=instruction,
        action=GuidanceAction.CLICK,
        target=target,
        verify=VerificationSpec(
            kind=VerificationKind.TARGET_FOCUSED,
            pending_hint=pending_hint or f"{instruction}.",
        ),
    )


def enter_value(
    *,
    step_id: str,
    index: int,
    title: str,
    instruction: str,
    target: TargetQuery,
    expected_value: str,
    pending_hint: str = "",
) -> PlannedStep:
    return PlannedStep(
        id=step_id,
        index=index,
        title=title,
        instruction=instruction,
        action=GuidanceAction.TYPE,
        target=target,
        verify=VerificationSpec(
            kind=VerificationKind.REQUESTED_VALUE,
            expected_value=expected_value,
            value_match=ValueMatchMode.SEMANTIC,
            pending_hint=pending_hint or f"{instruction}.",
            mismatch_hint=(
                f"That isn't what this step needs. Enter “{expected_value}”."
            ),
        ),
    )


def navigate_to_host(
    *,
    step_id_prefix: str,
    index: int,
    host: str,
    url_to_type: str,
    address_target: TargetQuery,
) -> list[PlannedStep]:
    host_key = host.replace(".", "-")
    return [
        focus_control(
            step_id=f"{step_id_prefix}-focus-address",
            index=index,
            title="Open the address bar",
            instruction="Click the address bar",
            target=address_target,
            pending_hint="Click the highlighted address bar.",
        ),
        PlannedStep(
            id=f"{step_id_prefix}-navigate",
            index=index + 1,
            title=f"Go to {host}",
            instruction=f"Type {url_to_type} and press Return",
            action=GuidanceAction.TYPE,
            target=address_target,
            verify=VerificationSpec(
                kind=VerificationKind.URL_HOST_MATCH,
                expected=[host.lower()],
                pending_hint=f"Type {url_to_type}, then press Return.",
            ),
        ),
    ]


def click_and_verify(
    *,
    step_id: str,
    index: int,
    title: str,
    instruction: str,
    target: TargetQuery,
    verify: VerificationSpec,
) -> PlannedStep:
    return PlannedStep(
        id=step_id,
        index=index,
        title=title,
        instruction=instruction,
        action=GuidanceAction.CLICK,
        target=target,
        verify=verify,
    )


def reindex(steps: list[PlannedStep]) -> list[PlannedStep]:
    out: list[PlannedStep] = []
    for i, step in enumerate(steps):
        out.append(step.model_copy(update={"index": i}))
    return out
