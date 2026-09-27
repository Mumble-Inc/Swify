"""Execute the existing LangGraph orchestrator (shared by CLI and UI)."""

from __future__ import annotations

from events import EventSink, publish_event
from graph.builder import build_graph
from graph.context import OrchestratorContext
from llm.errors import LLMUsageTrace
from llm.factory import create_llm_provider
from run_failure import publish_run_failed, terminal_failure_from_state
from state.schema import initial_state
from config import redact_run_config
from state.models import RunConfig
from tools.registry import build_registry


def execute_run(
    goal: str,
    config: RunConfig,
    *,
    run_id: str | None = None,
    event_sink: EventSink | None = None,
) -> dict:
    publish_event(
        event_sink,
        "run_started",
        f"Run started: {goal[:120]}",
        run_id=run_id,
        data={"goal": goal},
    )
    usage_trace = LLMUsageTrace()
    try:
        llm = create_llm_provider(
            config,
            event_sink=event_sink,
            run_id=run_id,
            usage_trace=usage_trace,
        )
    except Exception as exc:  # noqa: BLE001 — surface provider/config errors
        publish_run_failed(
            event_sink,
            str(exc),
            run_id=run_id,
            phase="provider",
            error_type=type(exc).__name__,
        )
        raise

    tools = build_registry(config.repo_root, config.verify_commands)
    ctx = OrchestratorContext(
        llm=llm,
        config=config,
        tools=tools,
        run_id=run_id,
        event_sink=event_sink,
        llm_usage=usage_trace,
    )
    graph = build_graph(ctx)
    try:
        result = graph.invoke(initial_state(goal, redact_run_config(config)))
        if usage_trace.attempts or usage_trace.successful_model:
            result = dict(result)
            result["llm_usage"] = usage_trace.to_dict()
    except Exception as exc:  # noqa: BLE001 — surface to UI/CLI
        publish_run_failed(
            event_sink,
            str(exc),
            run_id=run_id,
            phase="orchestrator",
            error_type=type(exc).__name__,
        )
        raise

    failure = terminal_failure_from_state(result)
    if failure:
        publish_run_failed(
            event_sink,
            failure["error"],
            run_id=run_id,
            phase=failure["phase"],
            error_type=failure["error_type"],
            details=failure.get("details"),
        )
    else:
        publish_event(event_sink, "run_completed", "Run finished", run_id=run_id)
    return result
