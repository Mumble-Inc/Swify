"""Detect unsafe concurrent mission overlap."""

from __future__ import annotations

from control.models import AgentRole, MissionPlan, MissionPlanItem


def _is_directory_path(path: str) -> bool:
    normalized = path.rstrip("/")
    if not normalized:
        return True
    leaf = normalized.rsplit("/", 1)[-1]
    return "." not in leaf


def _path_covers(prefix: str, target: str) -> bool:
    pre = prefix.rstrip("/") + "/"
    tgt = target.rstrip("/")
    return tgt.startswith(pre) or tgt + "/" == pre


def paths_writable_overlap(left: str, right: str) -> bool:
    if left.rstrip("/") == right.rstrip("/"):
        return True
    if _is_directory_path(left) and _path_covers(left, right):
        return True
    if _is_directory_path(right) and _path_covers(right, left):
        return True
    return False


def mission_paths_overlap(left: MissionPlanItem, right: MissionPlanItem) -> bool:
    for lp in left.allowed_paths:
        for rp in right.allowed_paths:
            if paths_writable_overlap(lp, rp):
                return True
    return False


def _specific_files(paths: list[str]) -> set[str]:
    return {p.rstrip("/") for p in paths if "." in p.rsplit("/", 1)[-1]}


def _pair_ordered(a: MissionPlanItem, b: MissionPlanItem) -> bool:
    return b.id in a.dependencies or a.id in b.dependencies


def _add_test_after_impl_dependency(left: MissionPlanItem, right: MissionPlanItem) -> None:
    if "test" in right.id.lower() or right.role == AgentRole.TEST_ENGINEER:
        if left.id not in right.dependencies:
            right.dependencies.append(left.id)
        return
    if "test" in left.id.lower() or left.role == AgentRole.TEST_ENGINEER:
        if right.id not in left.dependencies:
            left.dependencies.append(right.id)
        return
    if right.role == AgentRole.BACKEND_ENGINEER and left.role == AgentRole.TEST_ENGINEER:
        if left.id not in right.dependencies:
            right.dependencies.append(left.id)
        return
    if left.role == AgentRole.BACKEND_ENGINEER and right.role == AgentRole.TEST_ENGINEER:
        if right.id not in left.dependencies:
            right.dependencies.append(right.id)
        return
    raise ValueError(
        f"Missions {left.id} and {right.id} overlap writable paths without a dependency; "
        "split missions or add an explicit dependency."
    )


def enforce_concurrency_safety(plan: MissionPlan) -> MissionPlan:
    """Serialize missions that can touch the same files or directory trees."""
    missions = [m.model_copy(deep=True) for m in plan.missions]
    for i, left in enumerate(missions):
        for right in missions[i + 1 :]:
            if _pair_ordered(left, right):
                continue
            shared_files = _specific_files(left.allowed_paths) & _specific_files(right.allowed_paths)
            if shared_files:
                _add_test_after_impl_dependency(left, right)
                continue
            if mission_paths_overlap(left, right):
                _add_test_after_impl_dependency(left, right)
    return MissionPlan(missions=missions)
