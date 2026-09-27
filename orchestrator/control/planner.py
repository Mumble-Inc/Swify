"""Mission decomposition from a high-level goal."""

from __future__ import annotations

import json
import re
from pathlib import Path

from control.models import AgentRole, MissionPlan, MissionPlanItem
from tools.path_policy import assert_writable_related_path

DEFAULT_BACKEND_VERIFY = "cd backend && .venv/bin/pytest -q"


def repo_inventory_paths(repo_root: Path) -> set[str]:
    paths: set[str] = set()
    for area in ("backend", "shared", "docs"):
        root = repo_root / area
        if root.exists():
            paths.add(f"{area}/")
    for rel in (
        "backend/app/main.py",
        "backend/app/api/v1/router.py",
        "backend/app/schemas/common.py",
        "backend/app/services/session_service.py",
        "backend/tests/test_health.py",
    ):
        if (repo_root / rel).exists():
            paths.add(rel)
    return paths


def validate_plan(plan: MissionPlan, repo_root: Path) -> None:
    from control.inventory import collect_writable_inventory

    inventory = set(repo_inventory_paths(repo_root)) | set(collect_writable_inventory(repo_root))
    seen: set[str] = set()
    for item in plan.missions:
        if item.id in seen:
            raise ValueError(f"Duplicate mission id: {item.id}")
        seen.add(item.id)
        for path in item.allowed_paths:
            assert_writable_related_path(path)
            if not _path_allowed_in_inventory(path, inventory):
                raise ValueError(f"Path not in repository inventory: {path}")
    ids = {m.id for m in plan.missions}
    for item in plan.missions:
        for dep in item.dependencies:
            if dep not in ids:
                raise ValueError(f"Unknown dependency {dep} for {item.id}")
            if dep == item.id:
                raise ValueError(f"Mission cannot depend on itself: {item.id}")


def _path_allowed_in_inventory(path: str, inventory: set[str]) -> bool:
    normalized = path.rstrip("/")
    if normalized in inventory or f"{normalized}/" in inventory:
        return True
    for entry in inventory:
        entry_clean = entry.rstrip("/")
        if normalized.startswith(entry_clean + "/"):
            return True
        if entry_clean.endswith("/") and normalized.startswith(entry_clean):
            return True
    # New file under known writable tree: backend/foo/bar.py
    for prefix in ("backend/", "shared/", "docs/"):
        if normalized.startswith(prefix):
            parent = normalized.rsplit("/", 1)[0] + "/"
            if parent in inventory or any(e.rstrip("/") == parent.rstrip("/") for e in inventory):
                return True
            if any(e.startswith(prefix) for e in inventory):
                return True
    return False


def _goal_wants_backend_test_split(lowered: str) -> bool:
    wants_tests = bool(
        re.search(r"\b(tests?|pytest|test coverage|comprehensive testing)\b", lowered)
    )
    wants_backend = any(
        token in lowered
        for token in ("backend", "endpoint", "api", "fastapi", "session state", "router")
    )
    return wants_tests and wants_backend


def _backend_impl_and_tests_plan(goal: str, *, impl_objective: str, test_objective: str) -> MissionPlan:
    return MissionPlan(
        missions=[
            MissionPlanItem(
                id="backend-impl",
                title="Backend implementation",
                objective=impl_objective,
                role=AgentRole.BACKEND_ENGINEER,
                allowed_paths=["backend/app/"],
                dependencies=[],
                acceptance_criteria="Implementation meets the backend portion of the goal and is wired correctly.",
                verification_command=DEFAULT_BACKEND_VERIFY,
            ),
            MissionPlanItem(
                id="backend-tests",
                title="Tests",
                objective=test_objective,
                role=AgentRole.TEST_ENGINEER,
                allowed_paths=["backend/tests/"],
                dependencies=["backend-impl"],
                acceptance_criteria="pytest covers new behavior; suite passes.",
                verification_command=DEFAULT_BACKEND_VERIFY,
            ),
        ]
    )


def decompose_goal(goal: str, repo_root: Path) -> MissionPlan:
    """Rule-based planner for milestone + tests; extend with LLM later."""
    lowered = goal.lower()
    if "session state" in lowered and "endpoint" in lowered:
        return MissionPlan(
            missions=[
                MissionPlanItem(
                    id="backend-impl",
                    title="Backend implementation",
                    objective="Add a backend endpoint that returns the current Swify session state.",
                    role=AgentRole.BACKEND_ENGINEER,
                    allowed_paths=["backend/app/"],
                    dependencies=[],
                    acceptance_criteria="Endpoint exists, returns session state schema, wired in API router.",
                    verification_command=DEFAULT_BACKEND_VERIFY,
                ),
                MissionPlanItem(
                    id="backend-tests",
                    title="Tests",
                    objective="Add or extend pytest coverage for the session state endpoint.",
                    role=AgentRole.TEST_ENGINEER,
                    allowed_paths=["backend/tests/"],
                    dependencies=["backend-impl"],
                    acceptance_criteria="pytest passes for new session state tests.",
                    verification_command=DEFAULT_BACKEND_VERIFY,
                ),
            ]
        )
    if _goal_wants_backend_test_split(lowered):
        return _backend_impl_and_tests_plan(
            goal,
            impl_objective=goal,
            test_objective=f"Add or extend pytest coverage for: {goal}",
        )
    if "screen" in lowered and ("understanding" in lowered or "verification" in lowered):
        return MissionPlan(
            missions=[
                MissionPlanItem(
                    id="screen-understanding",
                    title="Screen understanding",
                    objective="Design and implement screen analysis interfaces under backend/ai.",
                    role=AgentRole.AI_ENGINEER,
                    allowed_paths=["backend/app/ai/", "docs/"],
                    dependencies=[],
                    acceptance_criteria="Screen understanding module documented and integrated.",
                    verification_command=DEFAULT_BACKEND_VERIFY,
                ),
                MissionPlanItem(
                    id="target-grounding",
                    title="Target grounding",
                    objective="Implement target coordinate normalization and grounding.",
                    role=AgentRole.AI_ENGINEER,
                    allowed_paths=["backend/app/ai/", "shared/"],
                    dependencies=["screen-understanding"],
                    acceptance_criteria="Grounding helpers available to verification flow.",
                    verification_command=DEFAULT_BACKEND_VERIFY,
                ),
                MissionPlanItem(
                    id="verification",
                    title="Verification",
                    objective="Implement verification pipeline for screen actions.",
                    role=AgentRole.AI_ENGINEER,
                    allowed_paths=["backend/app/ai/", "backend/tests/"],
                    dependencies=["target-grounding"],
                    acceptance_criteria="Verification hooks integrated with backend tests.",
                    verification_command=DEFAULT_BACKEND_VERIFY,
                ),
                MissionPlanItem(
                    id="tests",
                    title="Tests",
                    objective="Add pytest coverage for screen understanding and verification.",
                    role=AgentRole.TEST_ENGINEER,
                    allowed_paths=["backend/tests/", "backend/app/ai/"],
                    dependencies=["verification"],
                    acceptance_criteria="Backend pytest suite passes.",
                    verification_command=DEFAULT_BACKEND_VERIFY,
                ),
            ]
        )
    return MissionPlan(
        missions=[
            MissionPlanItem(
                id="implementation",
                title="Implementation",
                objective=goal,
                role=AgentRole.BACKEND_ENGINEER,
                allowed_paths=["backend/", "shared/", "docs/"],
                dependencies=[],
                acceptance_criteria="Goal implemented in allowed paths.",
                verification_command=DEFAULT_BACKEND_VERIFY,
            )
        ]
    )


def parse_llm_plan_json(raw: str) -> MissionPlan:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Planner returned invalid JSON: {exc}") from exc
    return MissionPlan.model_validate(data)
