from pathlib import Path

from state.models import RunConfig, Task, TaskStatus, VerifyResult
from state.schema import initial_state, set_tasks

from graph.routing import (
    route_after_review,
    route_after_verify,
    verification_execution_failed,
    verification_was_skipped,
)


def _state_with_task(attempts: int) -> dict:
    config = RunConfig(repo_root=Path("/tmp/repo"), max_attempts=2)
    state = initial_state("goal", config)
    task = Task(
        id="t1",
        title="t",
        description="d",
        related_paths=["backend/"],
        status=TaskStatus.IN_PROGRESS,
        attempts=attempts,
    )
    state["tasks"] = set_tasks([task])
    state["current_task_id"] = "t1"
    return state


def test_verification_skipped_is_not_execution_failure():
    results = [VerifyResult(skipped=True, skip_reason="No verify commands configured")]
    assert verification_was_skipped(results)
    assert not verification_execution_failed(results)


def test_route_after_verify_skipped_goes_to_review():
    state = _state_with_task(attempts=1)
    state["verify_results"] = [
        VerifyResult(skipped=True, skip_reason="No verify commands configured").model_dump(
            mode="json"
        )
    ]
    assert route_after_verify(state) == "review"


def test_route_after_verify_failed_command_retries():
    state = _state_with_task(attempts=1)
    state["verify_results"] = [
        VerifyResult(command="echo test", skipped=False, exit_code=1).model_dump(mode="json")
    ]
    assert route_after_verify(state) == "retry"


def test_route_after_verify_failed_command_fails_at_max_attempts():
    state = _state_with_task(attempts=2)
    state["verify_results"] = [
        VerifyResult(command="echo test", skipped=False, exit_code=1).model_dump(mode="json")
    ]
    assert route_after_verify(state) == "fail_task"


def test_route_after_review_rejects_when_not_approved_and_retries():
    state = _state_with_task(attempts=1)
    state["last_review"] = {
        "approved": False,
        "summary": "nope",
        "issues": ["bad diff"],
    }
    assert route_after_review(state) == "retry"
