"""Keep mission state in the canonical run record."""

from __future__ import annotations

from control.models import ControlRun, Mission


def apply_mission_to_run(run: ControlRun, mission: Mission) -> None:
    for index, existing in enumerate(run.missions):
        if existing.id == mission.id:
            run.missions[index] = mission
            return
    raise KeyError(f"Mission {mission.id} not found on run {run.run_id}")
