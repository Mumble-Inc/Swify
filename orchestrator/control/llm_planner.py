"""LLM-backed mission planner with validation and bounded correction."""

from __future__ import annotations

import json
import os
from pathlib import Path

from config import load_config
from control.inventory import inventory_context_block
from control.models import MissionPlan
from control.overlap import enforce_concurrency_safety
from control.planner import decompose_goal as heuristic_decompose
from control.planner import validate_plan
from llm.call import complete_structured
from llm.factory import create_llm_provider
from llm.protocol import Message
from ui.runtime_config import RUNTIME

PLANNER_SYSTEM = """You are Swify's mission planner. Decompose a high-level goal into parallel-safe missions.

Output ONLY valid JSON matching the schema. Rules:
- allowed_paths entries MUST be existing repo paths or directory prefixes under backend/, shared/, or docs/
- NEVER reference apps/, apps/desktop/, orchestrator/, .git/, .env*, or repository-root files
- Split work so missions that may run concurrently do NOT edit the same specific files
- Use roles: Backend Engineer, AI Engineer, Test Engineer (not Reviewer here)
- verification_command for backend work: cd backend && .venv/bin/pytest -q
- ids: lowercase kebab-case
"""


def plan_missions(goal: str, repo_root: Path) -> MissionPlan:
    mode = os.environ.get("SWIFY_MISSION_PLANNER", "auto").lower()
    if mode == "heuristic":
        plan = heuristic_decompose(goal, repo_root)
        return _finalize_plan(plan, repo_root)

    try:
        plan = _llm_plan_with_retry(goal, repo_root)
        return _finalize_plan(plan, repo_root)
    except Exception:
        if mode == "llm":
            raise
        plan = heuristic_decompose(goal, repo_root)
        return _finalize_plan(plan, repo_root)


def _finalize_plan(plan: MissionPlan, repo_root: Path) -> MissionPlan:
    plan = enforce_concurrency_safety(plan)
    validate_plan(plan, repo_root)
    return plan


def _llm_plan_with_retry(goal: str, repo_root: Path) -> MissionPlan:
    inventory = inventory_context_block(repo_root)
    last_error: str | None = None
    for attempt in range(2):
        user = _planner_user_prompt(goal, inventory, last_error)
        raw_plan = _call_planner_llm(user)
        try:
            return MissionPlan.model_validate(raw_plan)
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
    raise ValueError(f"Planner validation failed after correction: {last_error}")


def _planner_user_prompt(goal: str, inventory: str, correction: str | None) -> str:
    parts = [inventory, f"\n## Goal\n{goal}\n", "Return JSON: {\"missions\": [...]}"]
    if correction:
        parts.append(f"\n## Correction required\n{correction}\nFix the plan.")
    return "\n".join(parts)


def _call_planner_llm(user_prompt: str) -> dict:
    cfg = load_config()
    effective = RUNTIME.apply_to_run_config(cfg)
    if effective.llm_provider_name == "stub" or not (effective.openrouter_api_key or "").strip():
        raise ValueError("No LLM configured for planner")
    llm = create_llm_provider(effective)
    messages = [
        Message(role="system", content=PLANNER_SYSTEM),
        Message(role="user", content=user_prompt),
    ]
    result = complete_structured(llm, messages, MissionPlan, role="planner")
    return result.model_dump(mode="json")


def parse_planner_json(text: str) -> MissionPlan:
    data = json.loads(text)
    return MissionPlan.model_validate(data)
