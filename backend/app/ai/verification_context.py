"""Build verification requests with server-side context for AI verifiers."""

from __future__ import annotations

from app.ai.scenarios.registry import scenario_id_for_goal
from app.schemas.common import UserActionEvent, VerificationRequest
from app.storage.sqlite import SqliteStore


def events_to_context_dicts(events: list[UserActionEvent]) -> list[dict]:
    return [event.model_dump(mode="json") for event in events]


def enrich_verification_request(
    request: VerificationRequest,
    *,
    store: SqliteStore,
    task_id: str,
    goal: str,
) -> VerificationRequest:
    """Attach persisted events, goal, and scenario for verifier implementations."""
    return VerificationRequest(
        step_id=request.step_id,
        context={
            **request.context,
            "events": events_to_context_dicts(store.list_events(task_id)),
            "goal": goal,
            "scenario": scenario_id_for_goal(goal),
        },
    )
