"""Integration tests: scope_goal graph node (same path as UI/CLI runs)."""

from __future__ import annotations

from pathlib import Path

from graph.builder import build_graph
from graph.context import OrchestratorContext
from graph.nodes import make_scope_goal_node
from llm.stub import StubLLMProvider
from state.models import RunConfig
from state.schema import initial_state
from tools.registry import build_registry

SCREENFRAME_RUNTIME_GOAL = """Implement the ScreenFrame ingestion pipeline for Swify.

Add a typed ScreenFrame contract containing:
- a frame/image reference
- required metadata needed to identify the observation

Accept ScreenFrame observations through the existing WebSocket/session event architecture.

Validate incoming ScreenFrame data before it enters the task flow.

Pass the frame/image reference to the existing ScreenUnderstanding protocol and expose the resulting structured observation to the task flow without breaking the existing task state machine.

Add deterministic tests covering:
- ScreenFrame validation
- WebSocket ingestion
- ScreenUnderstanding invocation
- invalid/malformed frame handling
- failure handling

Update the relevant backend documentation to describe the ScreenFrame flow and contract.

Keep the implementation consistent with the existing backend architecture and protocols.

Do not modify:
- apps/
- apps/desktop/
- orchestrator/
- repository root files

Only make changes under backend/, shared/ if genuinely required for the contract, and docs/ if relevant.

The implementation must preserve all existing behavior and tests."""

SCREENFRAME_RUNTIME_GOAL_EN_DASH = SCREENFRAME_RUNTIME_GOAL.replace(
    "Do not modify:\n- apps/\n- apps/desktop/\n- orchestrator/\n- repository root files",
    "Do not modify:\n– apps/\n– apps/desktop/\n– orchestrator/\n– repository root files",
)


def _scope_node_result(goal: str, tmp_path: Path) -> dict:
    config = RunConfig(repo_root=tmp_path, llm_provider_name="stub")
    ctx = OrchestratorContext(
        llm=StubLLMProvider(),
        config=config,
        tools=build_registry(tmp_path, []),
    )
    node = make_scope_goal_node(ctx)
    state = initial_state(goal, config)
    return node(state)


def test_scope_goal_node_allows_screenframe_runtime_goal(tmp_path: Path):
    out = _scope_node_result(SCREENFRAME_RUNTIME_GOAL, tmp_path)
    assert out.get("scope_blocked") is False
    assert out.get("blocker_message") is None


def test_scope_goal_node_allows_screenframe_goal_with_en_dash_bullets(tmp_path: Path):
    out = _scope_node_result(SCREENFRAME_RUNTIME_GOAL_EN_DASH, tmp_path)
    assert out.get("scope_blocked") is False


def test_scope_goal_node_blocks_orchestrator_modification_goal(tmp_path: Path):
    out = _scope_node_result("Modify orchestrator/graph/nodes.py", tmp_path)
    assert out.get("scope_blocked") is True
    assert "orchestrator/" in (out.get("blocker_message") or "").lower()


def test_full_graph_scope_goal_screenframe_allowed(tmp_path: Path):
    config = RunConfig(repo_root=tmp_path, llm_provider_name="stub")
    ctx = OrchestratorContext(
        llm=StubLLMProvider(),
        config=config,
        tools=build_registry(tmp_path, []),
    )
    result = build_graph(ctx).invoke(initial_state(SCREENFRAME_RUNTIME_GOAL, config))
    assert result.get("scope_blocked") is False


def test_full_graph_scope_goal_orchestrator_edit_blocked(tmp_path: Path):
    config = RunConfig(repo_root=tmp_path, llm_provider_name="stub")
    ctx = OrchestratorContext(
        llm=StubLLMProvider(),
        config=config,
        tools=build_registry(tmp_path, []),
    )
    result = build_graph(ctx).invoke(
        initial_state("Modify orchestrator/graph/nodes.py", config)
    )
    assert result.get("scope_blocked") is True
