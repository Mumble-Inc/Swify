"""Build verification requests with server-side context for AI verifiers."""

from __future__ import annotations

from typing import Any

from app.ai.platform.macos_accessibility import probe_safari_address_field_focused
from app.ai.scenarios.registry import scenario_id_for_goal
from app.schemas.common import UserActionEvent, VerificationRequest
from app.services.guidance_debug import get_guidance_debug
from app.storage.sqlite import SqliteStore


def events_to_context_dicts(events: list[UserActionEvent]) -> list[dict]:
    return [event.model_dump(mode="json") for event in events]


def enrich_verification_request(
    request: VerificationRequest,
    *,
    store: SqliteStore,
    task_id: str,
    goal: str,
    screen_frame_ref: str | None = None,
    screen_updated_at: str | None = None,
) -> VerificationRequest:
    """Attach persisted events, goal, scenario, and frame lineage for verifiers."""
    context: dict[str, Any] = {
        **request.context,
        "events": events_to_context_dicts(store.list_events(task_id)),
        "goal": goal,
        "scenario": scenario_id_for_goal(goal),
    }

    guidance_dbg = get_guidance_debug(task_id) or {}
    context["guidance_frame_ref"] = guidance_dbg.get("frame_ref") or ""
    context["guidance_frame_captured_at"] = guidance_dbg.get("guidance_frame_captured_at")

    if screen_frame_ref:
        context["verification_frame_ref"] = screen_frame_ref
    if screen_updated_at:
        context["verification_frame_captured_at"] = screen_updated_at

    client_ax = request.context.get("address_bar_focused")
    if client_ax is True:
        context["address_bar_focused"] = True
    else:
        probed = probe_safari_address_field_focused()
        if probed is not None:
            context["address_bar_focused"] = probed
            context["address_bar_focused_source"] = "macos_accessibility"

    return VerificationRequest(step_id=request.step_id, context=context)
