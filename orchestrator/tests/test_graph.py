from pathlib import Path

from graph.builder import build_graph
from graph.context import OrchestratorContext
from llm.stub import StubLLMProvider
from state.models import RunConfig, TaskStatus
from state.schema import get_tasks, initial_state
from tools.registry import build_registry


def _seed_stub_plan_paths(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir(exist_ok=True)
    (tmp_path / "backend").mkdir(parents=True)
    (tmp_path / "shared").mkdir(parents=True)


def test_graph_completes_with_stub_and_skipped_verify(tmp_path: Path):
    _seed_stub_plan_paths(tmp_path)
    config = RunConfig(
        repo_root=tmp_path,
        max_attempts=2,
        verify_commands=[],
        llm_provider_name="stub",
    )
    ctx = OrchestratorContext(
        llm=StubLLMProvider(),
        config=config,
        tools=build_registry(tmp_path, []),
    )
    graph = build_graph(ctx)
    result = graph.invoke(initial_state("Update documentation in docs/", config))

    tasks = get_tasks(result)
    assert len(tasks) == 1
    assert tasks[0].status == TaskStatus.DONE
    audit = "\n".join(result.get("audit_log") or [])
    assert "Verification skipped" in audit
    assert "verification was skipped" not in audit.lower() or "Review" in audit


def test_graph_runs_verify_command_when_configured(tmp_path: Path):
    _seed_stub_plan_paths(tmp_path)
    script = tmp_path / "check.sh"
    script.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    script.chmod(0o755)
    command = f"sh {script.name}"
    config = RunConfig(
        repo_root=tmp_path,
        max_attempts=2,
        verify_commands=[command],
        llm_provider_name="stub",
    )
    ctx = OrchestratorContext(
        llm=StubLLMProvider(),
        config=config,
        tools=build_registry(tmp_path, [command]),
    )
    graph = build_graph(ctx)
    result = graph.invoke(initial_state("Run checks", config))
    tasks = get_tasks(result)
    assert tasks[0].status == TaskStatus.DONE
    audit = "\n".join(result.get("audit_log") or [])
    assert "Verification ran" in audit
    assert "exit=0" in audit
