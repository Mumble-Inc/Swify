from pathlib import Path

from state.models import RunConfig, Task, TaskStatus
from state.schema import find_next_pending, initial_state, set_tasks, update_task


def test_initial_state_shape():
    config = RunConfig(repo_root=Path("/tmp/repo"))
    state = initial_state("Build overlay prototype", config)
    assert state["goal"] == "Build overlay prototype"
    assert state["tasks"] == []
    assert state["current_task_id"] is None


def test_update_task_and_find_next_pending():
    tasks = [
        Task(id="1", title="a", description="d", related_paths=["docs/"], status=TaskStatus.DONE),
        Task(id="2", title="b", description="d", related_paths=["backend/"], status=TaskStatus.PENDING),
    ]
    updated = update_task(tasks, tasks[1].model_copy(update={"status": TaskStatus.IN_PROGRESS}))
    assert updated[1].status == TaskStatus.IN_PROGRESS
    assert find_next_pending(updated) is None
    tasks[1].status = TaskStatus.PENDING
    pending = find_next_pending(tasks)
    assert pending is not None
    assert pending.id == "2"
