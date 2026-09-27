"""Scope gate: Unicode bullets and invisible format characters (UI paste)."""

from __future__ import annotations

from pathlib import Path

from agents.scope import evaluate_goal_scope
from graph.nodes import make_scope_goal_node
from graph.context import OrchestratorContext
from llm.stub import StubLLMProvider
from state.models import RunConfig
from state.schema import initial_state
from tools.registry import build_registry

# U+2022 bullet, U+2060 word joiner, regular spaces (exact UI paste shape).
WJ = "\u2060"
BULLET = "\u2022"
EXCLUSION_BLOCK_UNICODE = f"""Do not modify:
{BULLET}{WJ} {WJ}apps/
{BULLET}{WJ} {WJ}apps/desktop/
{BULLET}{WJ} {WJ}orchestrator/
{BULLET}{WJ} {WJ}repository root files"""

RUNTIME_PREFIX = """Implement the ScreenFrame ingestion pipeline for Swify.

Add a typed ScreenFrame contract containing:
- a frame/image reference
- required metadata needed to identify the observation

Accept ScreenFrame observations through the existing WebSocket/session event architecture.

Validate incoming ScreenFrame data before it enters the task flow.

Pass the frame/image reference to the existing ScreenUnderstanding protocol.

Only make changes under backend/, shared/ if genuinely required for the contract, and docs/ if relevant.

"""


def _goal_with_exclusion_block(exclusion_block: str) -> str:
    return f"{RUNTIME_PREFIX}\n{exclusion_block}\n"


def _scope_goal_node_allows(goal: str, tmp_path: Path) -> bool:
    config = RunConfig(repo_root=tmp_path, llm_provider_name="stub")
    ctx = OrchestratorContext(
        llm=StubLLMProvider(),
        config=config,
        tools=build_registry(tmp_path, []),
    )
    out = make_scope_goal_node(ctx)(initial_state(goal, config))
    return out.get("scope_blocked") is False


def test_exact_unicode_bullet_word_joiner_exclusion_allowed():
    goal = _goal_with_exclusion_block(EXCLUSION_BLOCK_UNICODE)
    decision = evaluate_goal_scope(goal)
    assert decision.allowed is True
    assert "orchestrator/" not in (decision.blocker_message or "")


def test_exclusion_ascii_hyphen_allowed():
    block = """Do not modify:
- apps/
- apps/desktop/
- orchestrator/
- repository root files"""
    assert evaluate_goal_scope(_goal_with_exclusion_block(block)).allowed is True


def test_exclusion_en_dash_allowed():
    block = """Do not modify:
– apps/
– apps/desktop/
– orchestrator/
– repository root files"""
    assert evaluate_goal_scope(_goal_with_exclusion_block(block)).allowed is True


def test_exclusion_em_dash_allowed():
    block = """Do not modify:
— apps/
— apps/desktop/
— orchestrator/
— repository root files"""
    assert evaluate_goal_scope(_goal_with_exclusion_block(block)).allowed is True


def test_modify_orchestrator_graph_blocked():
    assert evaluate_goal_scope("Modify orchestrator/graph/nodes.py").allowed is False


def test_scope_goal_integration_unicode_bullets(tmp_path: Path):
    goal = _goal_with_exclusion_block(EXCLUSION_BLOCK_UNICODE)
    assert _scope_goal_node_allows(goal, tmp_path) is True


def test_scope_goal_integration_blocks_orchestrator_edit(tmp_path: Path):
    config = RunConfig(repo_root=tmp_path, llm_provider_name="stub")
    ctx = OrchestratorContext(
        llm=StubLLMProvider(),
        config=config,
        tools=build_registry(tmp_path, []),
    )
    out = make_scope_goal_node(ctx)(initial_state("Modify orchestrator/graph/nodes.py", config))
    assert out.get("scope_blocked") is True
