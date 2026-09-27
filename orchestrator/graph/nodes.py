"""LangGraph node implementations."""

from __future__ import annotations

from agents.edit_validation import validate_implement_file_edits
from agents.fix_feedback import compose_fix_feedback
from agents.implement_inspection import gather_implement_inspection
from agents.plan_validation import format_planning_failure, validate_plan_tasks
from agents.repo_context import (
    build_planning_context,
    build_repository_context,
)
from agents.scope import evaluate_goal_scope
from agents.summary import build_run_summary
from agents.tester import resolve_verify_commands
from agents.worker import implement_task, plan_tasks, review_task
from graph.context import OrchestratorContext
from graph.routing import verification_execution_failed
from state.models import ReviewResult, Task, TaskStatus
from state.schema import (
    OrchestratorGraphState,
    append_audit,
    find_next_pending,
    get_current_task,
    get_run_config,
    get_tasks,
    last_review_from_state,
    merge_files_changed,
    set_tasks,
    update_task,
    verify_results_from_state,
)
from pydantic import ValidationError

from events import publish_event
from llm.errors import LLMError
from run_failure import publish_phase_failed
from tools.base import ToolError
from tools.path_policy import diff_touches_protected_path


def _emit(ctx: OrchestratorContext, event_type: str, message: str, **data) -> None:
    task_id = data.pop("task_id", None)
    publish_event(
        ctx.event_sink,
        event_type,
        message,
        run_id=ctx.run_id,
        task_id=task_id,
        data=data,
    )


def make_scope_goal_node(ctx: OrchestratorContext):
    def scope_goal_node(state: OrchestratorGraphState) -> OrchestratorGraphState:
        goal = state["goal"]
        decision = evaluate_goal_scope(goal)
        if decision.allowed:
            _emit(ctx, "scope_checked", "Scope gate: goal allowed for backend/AI work.", allowed=True)
            return {
                "scope_blocked": False,
                "blocker_message": None,
                "suggested_manual_steps": [],
                "audit_log": append_audit(state, "Scope gate: goal allowed for backend/AI work."),
            }
        _emit(
            ctx,
            "scope_checked",
            f"Scope gate blocked: {decision.blocker_message}",
            allowed=False,
        )
        publish_phase_failed(
            ctx.event_sink,
            "scope",
            decision.blocker_message,
            run_id=ctx.run_id,
            error_type="scope_blocked",
            details={"suggested_manual_steps": decision.suggested_manual_steps},
        )
        return {
            "scope_blocked": True,
            "blocker_message": decision.blocker_message,
            "suggested_manual_steps": decision.suggested_manual_steps,
            "tasks": [],
            "current_task_id": None,
            "audit_log": append_audit(
                state,
                f"Scope gate blocked run: {decision.blocker_message}",
            ),
        }

    return scope_goal_node


def make_summarize_run_node(ctx: OrchestratorContext):
    def summarize_run_node(state: OrchestratorGraphState) -> OrchestratorGraphState:
        summary = build_run_summary(state)
        return {
            "run_summary": summary.model_dump(mode="json"),
            "audit_log": append_audit(state, "Run summary generated."),
        }

    return summarize_run_node


def make_plan_node(ctx: OrchestratorContext):
    def plan_node(state: OrchestratorGraphState) -> OrchestratorGraphState:
        if state.get("scope_blocked"):
            return {}

        goal = state["goal"]
        config = get_run_config(state)
        planning_context = build_planning_context(ctx.tools.filesystem, config.repo_root, goal)
        try:
            output = plan_tasks(ctx.llm, goal, planning_context)
            validate_plan_tasks(goal, output.tasks, config.repo_root)
        except (ValueError, ValidationError, RuntimeError, LLMError) as exc:
            message = format_planning_failure(exc)
            publish_phase_failed(
                ctx.event_sink,
                "plan",
                message,
                run_id=ctx.run_id,
                error_type=type(exc).__name__,
            )
            return {
                "error": message,
                "audit_log": append_audit(state, f"Planning failed: {message}"),
            }
        except Exception as exc:  # noqa: BLE001 — controlled planning failure at LLM boundary
            message = format_planning_failure(exc)
            publish_phase_failed(
                ctx.event_sink,
                "plan",
                message,
                run_id=ctx.run_id,
                error_type=type(exc).__name__,
            )
            return {
                "error": message,
                "audit_log": append_audit(state, f"Planning failed: {message}"),
            }
        tasks = output.tasks
        _emit(
            ctx,
            "plan_created",
            f"Planned {len(tasks)} task(s).",
            task_count=len(tasks),
            tasks=[t.model_dump(mode="json") for t in tasks],
        )
        next_task = find_next_pending(tasks)
        audit = append_audit(state, f"Planned {len(tasks)} task(s).")
        updates: OrchestratorGraphState = {
            "tasks": set_tasks(tasks),
            "audit_log": audit,
        }
        if next_task:
            next_task.status = TaskStatus.IN_PROGRESS
            tasks = update_task(tasks, next_task)
            updates["tasks"] = set_tasks(tasks)
            updates["current_task_id"] = next_task.id
            updates["audit_log"] = append_audit(
                {"audit_log": updates["audit_log"]},
                f"Selected task {next_task.id}: {next_task.title}",
            )
        return updates

    return plan_node


def make_implement_node(ctx: OrchestratorContext):
    def implement_node(state: OrchestratorGraphState) -> OrchestratorGraphState:
        goal = state["goal"]
        config = get_run_config(state)
        task = get_current_task(state)
        if not task:
            return {"error": "No current task to implement."}

        task.attempts += 1
        task.status = TaskStatus.IN_PROGRESS
        tasks = update_task(get_tasks(state), task)

        repository_context = build_repository_context(
            ctx.tools.filesystem, config.repo_root
        )
        inspection = gather_implement_inspection(
            ctx.tools.filesystem, config.repo_root, task, goal
        )
        fix_feedback = state.get("fix_feedback")
        _emit(
            ctx,
            "task_started",
            f"Implementing: {task.title}",
            task_id=task.id,
        )
        for path in sorted(inspection.inspected_paths):
            _emit(ctx, "file_read", f"Read {path}", task_id=task.id, path=path)
        try:
            output = implement_task(
                ctx.llm,
                goal,
                task,
                repository_context,
                inspection.context,
                fix_feedback=fix_feedback,
            )
            validate_implement_file_edits(
                output.file_edits,
                config.repo_root,
                goal,
                inspected_paths=inspection.inspected_paths,
            )
            if config.preview:
                preview = ctx.tools.filesystem.preview_file_edits(output.file_edits)
                audit = append_audit(
                    state,
                    f"Preview task {task.id}: {len(preview)} proposed edit(s); no files written.",
                )
                return {
                    "tasks": set_tasks(tasks),
                    "audit_log": audit,
                    "preview_edits": [item.model_dump(mode="json") for item in preview],
                    "verify_results": [],
                    "last_review": None,
                    "implement_error": None,
                    "fix_feedback": None,
                }

            written = ctx.tools.filesystem.apply_file_edits(output.file_edits)
            for path in written:
                _emit(ctx, "file_changed", f"Wrote {path}", task_id=task.id, path=path)
        except (ToolError, ValueError, OSError) as exc:
            return _implement_failure(state, tasks, task, exc, ctx)
        except Exception as exc:  # noqa: BLE001 — keep graph alive for unexpected edit/LLM errors
            return _implement_failure(state, tasks, task, exc, ctx)

        audit = append_audit(
            state,
            f"Implement task {task.id} attempt {task.attempts}: wrote {len(written)} file(s).",
        )
        return {
            "tasks": set_tasks(tasks),
            "audit_log": audit,
            "verify_results": [],
            "last_review": None,
            "implement_error": None,
            "preview_edits": [],
            "fix_feedback": None,
            "files_changed": merge_files_changed(state, written),
        }

    return implement_node


def _implement_failure(
    state: OrchestratorGraphState,
    tasks: list[Task],
    task: Task,
    exc: Exception,
    ctx: OrchestratorContext | None = None,
) -> OrchestratorGraphState:
    message = str(exc)
    if ctx is not None:
        publish_phase_failed(
            ctx.event_sink,
            "implement",
            message,
            run_id=ctx.run_id,
            error_type=type(exc).__name__,
            details={"task_id": task.id},
        )
    feedback = compose_fix_feedback(implement_error=message)
    return {
        "tasks": set_tasks(tasks),
        "implement_error": message,
        "fix_feedback": feedback,
        "audit_log": append_audit(
            state,
            f"Implement task {task.id} attempt {task.attempts} failed: {message}",
        ),
        "verify_results": [],
        "last_review": None,
    }


def make_verify_node(ctx: OrchestratorContext):
    def verify_node(state: OrchestratorGraphState) -> OrchestratorGraphState:
        config = get_run_config(state)
        task = get_current_task(state)
        commands = resolve_verify_commands(config, task)
        _emit(
            ctx,
            "verification_started",
            "Running verification",
            task_id=task.id if task else None,
            commands=commands,
        )
        results = ctx.tools.shell.run_verify_commands(commands)
        if results and all(r.skipped for r in results):
            audit = append_audit(state, "Verification skipped: no commands configured.")
            _emit(
                ctx,
                "verification_finished",
                "Verification skipped",
                task_id=task.id if task else None,
                results=[r.model_dump(mode="json") for r in results],
            )
            return {
                "verify_results": [r.model_dump(mode="json") for r in results],
                "audit_log": audit,
            }

        summary = ", ".join(f"{r.command} exit={r.exit_code}" for r in results if not r.skipped)
        audit = append_audit(state, f"Verification ran: {summary}")
        updates: OrchestratorGraphState = {
            "verify_results": [r.model_dump(mode="json") for r in results],
            "audit_log": audit,
        }
        if verification_execution_failed(results):
            updates["fix_feedback"] = compose_fix_feedback(verify_results=results)
            publish_phase_failed(
                ctx.event_sink,
                "verify",
                summary,
                run_id=ctx.run_id,
                error_type="verification_failed",
                details={"results": [r.model_dump(mode="json") for r in results]},
            )
        _emit(
            ctx,
            "verification_finished",
            summary,
            task_id=task.id if task else None,
            results=[r.model_dump(mode="json") for r in results],
        )
        return updates

    return verify_node


def make_review_node(ctx: OrchestratorContext):
    def review_node(state: OrchestratorGraphState) -> OrchestratorGraphState:
        goal = state["goal"]
        task = get_current_task(state)
        if not task:
            return {"error": "No current task to review."}

        _emit(ctx, "review_started", f"Reviewing task {task.id}", task_id=task.id)
        scoped_paths = list(task.related_paths)
        try:
            diff = ctx.tools.git.diff(scoped_paths)
        except ToolError as exc:
            diff = f"(git diff unavailable: {exc})"

        protected = diff_touches_protected_path(diff)
        if protected:
            review_model = ReviewResult(
                approved=False,
                summary="Diff touches protected paths outside this orchestrator's scope.",
                issues=[f"Protected path in diff: {path}" for path in protected],
            )
            feedback = compose_fix_feedback(review=review_model)
            audit = append_audit(
                state,
                f"Review task {task.id}: rejected protected paths in diff.",
            )
            publish_phase_failed(
                ctx.event_sink,
                "review",
                review_model.summary,
                run_id=ctx.run_id,
                error_type="protected_path",
                details={"issues": review_model.issues, "task_id": task.id},
            )
            _emit(
                ctx,
                "review_finished",
                review_model.summary,
                task_id=task.id,
                approved=False,
                issues=review_model.issues,
            )
            return {
                "last_review": review_model.model_dump(mode="json"),
                "fix_feedback": feedback,
                "audit_log": audit,
            }

        config = get_run_config(state)
        repository_context = build_repository_context(
            ctx.tools.filesystem, config.repo_root
        )
        verify_results = verify_results_from_state(state)
        review = review_task(
            ctx.llm, goal, task, diff, verify_results, repository_context
        )
        audit = append_audit(
            state,
            f"Review task {task.id}: approved={review.approved} — {review.summary}",
        )
        updates: OrchestratorGraphState = {
            "last_review": review.model_dump(mode="json"),
            "audit_log": audit,
        }
        if not review.approved:
            updates["fix_feedback"] = compose_fix_feedback(review=review)
            publish_phase_failed(
                ctx.event_sink,
                "review",
                review.summary,
                run_id=ctx.run_id,
                error_type="review_rejected",
                details={"issues": review.issues, "task_id": task.id},
            )
        _emit(
            ctx,
            "review_finished",
            review.summary,
            task_id=task.id,
            approved=review.approved,
            issues=review.issues,
        )
        return updates

    return review_node


def make_complete_task_node(ctx: OrchestratorContext):
    def complete_task_node(state: OrchestratorGraphState) -> OrchestratorGraphState:
        task = get_current_task(state)
        if not task:
            return {}
        task.status = TaskStatus.DONE
        _emit(ctx, "task_completed", f"Completed {task.title}", task_id=task.id)
        tasks = update_task(get_tasks(state), task)
        next_task = find_next_pending(tasks)
        updates: OrchestratorGraphState = {
            "tasks": set_tasks(tasks),
            "verify_results": [],
            "last_review": None,
            "fix_feedback": None,
            "audit_log": append_audit(state, f"Completed task {task.id}."),
        }
        if next_task:
            next_task.status = TaskStatus.IN_PROGRESS
            tasks = update_task(tasks, next_task)
            updates["tasks"] = set_tasks(tasks)
            updates["current_task_id"] = next_task.id
            updates["audit_log"] = append_audit(
                {"audit_log": updates["audit_log"]},
                f"Selected task {next_task.id}: {next_task.title}",
            )
        else:
            updates["current_task_id"] = None
        return updates

    return complete_task_node


def make_fail_task_node(ctx: OrchestratorContext):
    def fail_task_node(state: OrchestratorGraphState) -> OrchestratorGraphState:
        task = get_current_task(state)
        if not task:
            return {}
        task.status = TaskStatus.FAILED
        tasks = update_task(get_tasks(state), task)
        next_task = find_next_pending(tasks)
        updates: OrchestratorGraphState = {
            "tasks": set_tasks(tasks),
            "verify_results": [],
            "last_review": None,
            "audit_log": append_audit(state, f"Failed task {task.id} after max attempts."),
        }
        if next_task:
            next_task.status = TaskStatus.IN_PROGRESS
            tasks = update_task(tasks, next_task)
            updates["tasks"] = set_tasks(tasks)
            updates["current_task_id"] = next_task.id
            updates["fix_feedback"] = None
        else:
            updates["current_task_id"] = None
        return updates

    return fail_task_node


def make_retry_node(ctx: OrchestratorContext):
    def retry_node(state: OrchestratorGraphState) -> OrchestratorGraphState:
        task = get_current_task(state)
        if not task:
            return {}

        verify_results = verify_results_from_state(state)
        review = last_review_from_state(state)
        feedback = state.get("fix_feedback")
        if not feedback:
            feedback = compose_fix_feedback(
                verify_results=verify_results,
                review=review,
                implement_error=state.get("implement_error"),
            )

        _emit(
            ctx,
            "retry_started",
            f"Retrying task {task.id}",
            task_id=task.id,
            attempt=task.attempts,
            fix_feedback=feedback,
        )
        return {
            "audit_log": append_audit(
                state,
                f"Retrying task {task.id} (attempt {task.attempts} completed).",
            ),
            "verify_results": [],
            "last_review": None,
            "implement_error": None,
            "fix_feedback": feedback,
        }

    return retry_node
