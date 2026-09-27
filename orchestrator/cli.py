"""CLI entrypoint for the Swify build orchestrator."""

from __future__ import annotations

import argparse
import json
import sys

from config import load_config
from preview_output import print_preview_report
from runner import execute_run
from state.schema import get_tasks, run_summary_from_state


def _print_run_summary(result: dict) -> None:
    summary = run_summary_from_state(result)
    if not summary:
        return
    print("\n=== Run summary ===")
    print(f"Goal: {summary.goal}")
    if summary.tasks_completed:
        print(f"Tasks completed: {', '.join(summary.tasks_completed)}")
    if summary.tasks_failed:
        print(f"Tasks failed: {', '.join(summary.tasks_failed)}")
    if summary.files_changed:
        print(f"Files changed: {', '.join(summary.files_changed)}")
    if summary.blockers:
        print("Blockers:")
        for item in summary.blockers:
            print(f"  - {item}")
    if summary.review_issues:
        print("Review issues:")
        for item in summary.review_issues:
            print(f"  - {item}")
    if summary.verification_results:
        print("Verification:")
        for item in summary.verification_results:
            if item.skipped:
                print(f"  - skipped: {item.skip_reason}")
            else:
                print(f"  - {item.command!r} exit={item.exit_code}")
    if summary.suggested_manual_steps:
        print("Suggested manual steps:")
        for step in summary.suggested_manual_steps:
            print(f"  - {step}")


def _launch_ui(ui_argv: list[str]) -> int:
    from ui.cli import run_ui

    return run_ui(ui_argv)


def main(argv: list[str] | None = None) -> int:
    raw = list(argv) if argv is not None else sys.argv[1:]
    if raw and raw[0] == "ui":
        return _launch_ui(raw[1:])

    parser = argparse.ArgumentParser(description="Swify backend/AI orchestrator")
    parser.add_argument(
        "goal",
        nargs="?",
        default="",
        help="High-level development goal for this run",
    )
    parser.add_argument(
        "--goal",
        dest="goal_flag",
        default="",
        help="Development goal (alternative to positional argument)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Force stub LLM provider (no external model calls)",
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Run plan/implement with the configured LLM but do not write any files",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print final state as JSON",
    )
    args = parser.parse_args(argv)

    goal = (args.goal_flag or args.goal).strip()
    if not goal:
        parser.error("A development goal is required.")

    config = load_config()
    if args.dry_run:
        config = config.model_copy(update={"llm_provider_name": "stub"})
    if args.preview:
        config = config.model_copy(update={"preview": True})

    result = execute_run(goal, config)

    if args.json:
        print(json.dumps(result, indent=2, default=str))
        if result.get("scope_blocked"):
            return 2
        if result.get("bootstrap_required"):
            return 2
        if result.get("error"):
            return 1
        return 0

    if config.preview:
        return print_preview_report(result, goal, config)

    tasks = get_tasks(result)
    print(f"Goal: {goal}")
    print(f"Provider: {config.llm_provider_name}")
    if result.get("scope_blocked"):
        print("\nRun blocked by scope gate:")
        print(f"  {result.get('blocker_message')}")
        _print_run_summary(result)
        print("\nAudit log:")
        for line in result.get("audit_log") or []:
            print(f"  • {line}")
        return 2
    if result.get("bootstrap_required"):
        print("\nBootstrap required (not an implementation result):")
        print(f"  {result.get('planning_report')}")
        print("\nAudit log:")
        for line in result.get("audit_log") or []:
            print(f"  • {line}")
        return 2
    for task in tasks:
        print(f"  - [{task.status}] {task.id}: {task.title}")
    print("Audit log:")
    for line in result.get("audit_log") or []:
        print(f"  • {line}")
    _print_run_summary(result)
    if result.get("error"):
        print(f"Error: {result['error']}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
