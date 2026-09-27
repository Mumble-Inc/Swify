"""Mission dependency resolution."""

from __future__ import annotations

from control.models import Mission, MissionStatus


def validate_dependency_graph(missions: list[Mission]) -> None:
    ids = {m.id for m in missions}
    for mission in missions:
        for dep in mission.dependencies:
            if dep not in ids:
                raise ValueError(f"Mission {mission.id} depends on unknown mission {dep}")
    _detect_cycle(missions)


def _detect_cycle(missions: list[Mission]) -> None:
    ids = {m.id for m in missions}
    graph = {m.id: list(m.dependencies) for m in missions}
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node: str) -> None:
        if node in visiting:
            raise ValueError(f"Dependency cycle detected at {node}")
        if node in visited:
            return
        visiting.add(node)
        for dep in graph.get(node, []):
            if dep in ids:
                visit(dep)
        visiting.remove(node)
        visited.add(node)

    for mid in ids:
        visit(mid)


def ready_missions(missions: list[Mission]) -> list[Mission]:
    completed = {m.id for m in missions if m.status == MissionStatus.COMPLETED}
    ready: list[Mission] = []
    for mission in missions:
        if mission.status not in {
            MissionStatus.QUEUED,
            MissionStatus.BLOCKED,
            MissionStatus.READY,
        }:
            continue
        if all(dep in completed for dep in mission.dependencies):
            if mission.status == MissionStatus.BLOCKED:
                mission.status = MissionStatus.READY
            if mission.status == MissionStatus.QUEUED:
                mission.status = MissionStatus.READY
            ready.append(mission)
        elif mission.status in {MissionStatus.QUEUED, MissionStatus.READY}:
            mission.status = MissionStatus.BLOCKED
    return ready


def blocked_reason(mission: Mission, missions: list[Mission]) -> str | None:
    if mission.status != MissionStatus.BLOCKED:
        return None
    completed = {m.id for m in missions if m.status == MissionStatus.COMPLETED}
    waiting = [dep for dep in mission.dependencies if dep not in completed]
    if not waiting:
        return None
    titles = []
    for dep in waiting:
        match = next((m for m in missions if m.id == dep), None)
        titles.append(match.title if match else dep)
    return ", ".join(titles)
