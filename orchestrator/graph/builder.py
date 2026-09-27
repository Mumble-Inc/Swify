"""Assemble and compile the orchestrator LangGraph."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from graph.context import OrchestratorContext
from graph.nodes import (
    make_complete_task_node,
    make_fail_task_node,
    make_implement_node,
    make_plan_node,
    make_retry_node,
    make_review_node,
    make_scope_goal_node,
    make_summarize_run_node,
    make_verify_node,
)
from graph.routing import (
    route_after_implement,
    route_after_plan,
    route_after_review,
    route_after_scope,
    route_after_task_resolution,
    route_after_verify,
)
from state.schema import OrchestratorGraphState


def build_graph(ctx: OrchestratorContext):
    workflow = StateGraph(OrchestratorGraphState)

    workflow.add_node("scope_goal", make_scope_goal_node(ctx))
    workflow.add_node("plan_tasks", make_plan_node(ctx))
    workflow.add_node("implement_task", make_implement_node(ctx))
    workflow.add_node("verify_task", make_verify_node(ctx))
    workflow.add_node("review_task", make_review_node(ctx))
    workflow.add_node("complete_task", make_complete_task_node(ctx))
    workflow.add_node("fail_task", make_fail_task_node(ctx))
    workflow.add_node("retry_task", make_retry_node(ctx))
    workflow.add_node("summarize_run", make_summarize_run_node(ctx))

    workflow.add_edge(START, "scope_goal")
    workflow.add_conditional_edges(
        "scope_goal",
        route_after_scope,
        {"plan": "plan_tasks", "summarize": "summarize_run"},
    )
    workflow.add_conditional_edges(
        "plan_tasks",
        route_after_plan,
        {"implement": "implement_task", "summarize": "summarize_run"},
    )
    workflow.add_conditional_edges(
        "implement_task",
        route_after_implement,
        {
            "verify": "verify_task",
            "retry": "retry_task",
            "fail_task": "fail_task",
            "summarize": "summarize_run",
        },
    )
    workflow.add_conditional_edges(
        "verify_task",
        route_after_verify,
        {
            "review": "review_task",
            "retry": "retry_task",
            "fail_task": "fail_task",
        },
    )
    workflow.add_conditional_edges(
        "review_task",
        route_after_review,
        {
            "complete_task": "complete_task",
            "retry": "retry_task",
            "fail_task": "fail_task",
        },
    )
    workflow.add_edge("retry_task", "implement_task")
    workflow.add_conditional_edges(
        "complete_task",
        route_after_task_resolution,
        {"implement": "implement_task", "summarize": "summarize_run"},
    )
    workflow.add_conditional_edges(
        "fail_task",
        route_after_task_resolution,
        {"implement": "implement_task", "summarize": "summarize_run"},
    )
    workflow.add_edge("summarize_run", END)

    return workflow.compile()
