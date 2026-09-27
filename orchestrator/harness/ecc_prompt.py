"""ECC-aligned mission prompt context (no invented ECC APIs)."""

from __future__ import annotations

from pathlib import Path

from control.models import Mission, TestResult


def build_mission_prompt(mission: Mission, goal: str, repo_root: Path) -> str:
    ecc_cursor = repo_root / ".cursor"
    ecc_note = ""
    if ecc_cursor.exists():
        ecc_note = (
            "This repository has ECC Cursor adapter files under `.cursor/`. "
            "Follow ECC skills/agents for TDD, code review, and build-fix where appropriate.\n"
        )
    else:
        ecc_note = (
            "Use ECC-style engineering: plan briefly, implement with tests, self-review, fix build errors.\n"
        )
    allowed = ", ".join(mission.allowed_paths)
    return f"""# Swify mission (ECC + Cursor harness)

## Run goal
{goal}

## Mission
ID: {mission.id}
Title: {mission.title}
Role: {mission.role.value}

## Objective
{mission.description}

## Acceptance criteria
{mission.acceptance_criteria}

## Writable paths ONLY
{allowed}

## Hard restrictions (Swify policy — violations fail the mission)
- Do NOT modify: apps/, apps/desktop/, orchestrator/, .git/, .env*, repository-root files
- Writable areas: backend/, shared/, docs/ only
- Work only inside this git worktree checkout

{ecc_note}

## Verification
After implementation, ensure tests pass:
{mission.verification_command or "cd backend && .venv/bin/pytest -q"}

Implement the mission now. Prefer minimal, correct diffs.
"""


def _format_changed_files(changed: dict[str, list[str]]) -> str:
    lines: list[str] = []
    for key in ("added", "modified", "deleted"):
        for path in changed.get(key) or []:
            lines.append(f"- [{key}] {path}")
    return "\n".join(lines) if lines else "(no changed files detected)"


def build_mission_verifier_prompt(
    mission: Mission,
    goal: str,
    repo_root: Path,
    diff: str,
    changed_files: dict[str, list[str]],
    inventory_block: str,
    test_result: TestResult | None,
    previous_feedback: str,
) -> str:
    tests_block = "Tests have not been run yet in this verification cycle."
    if test_result is not None:
        tests_block = f"""Command: {test_result.command}
Exit code: {test_result.exit_code}
Passed: {test_result.passed}
stdout (tail):
```
{test_result.stdout[-6000:]}
```
stderr (tail):
```
{test_result.stderr[-4000:]}
```"""
    prior = previous_feedback.strip() or "(none — first verification attempt)"
    criteria = mission.acceptance_criteria or "(none specified)"
    return f"""# Swify mission independent verification (READ ONLY — do not modify files)

You are the Mission Verifier. Your job is to decide whether the implementation fully satisfies the mission — not whether pytest alone passed.

## Run goal
{goal}

## Mission (original requirements)
ID: {mission.id}
Title: {mission.title}
Role: {mission.role.value}

### Objective
{mission.description}

### Acceptance criteria
{criteria}

### Allowed writable paths (implementation scope)
{", ".join(mission.allowed_paths)}

## Implementation plan context
The implementation agent was instructed to meet the objective and criteria above within allowed paths.

## Files changed by implementation
{_format_changed_files(changed_files)}

## Diff vs base branch
```diff
{diff[-45000:]}
```

## Repository context (writable areas)
{inventory_block}

## Automated test output (orchestrator — treat as signal, not sole truth)
{tests_block}

## Previous fix-cycle feedback
{prior}

## Your verification duties
1. Re-read the original mission and acceptance criteria.
2. Inspect every changed file in the diff; trace wiring, contracts, and edge cases.
3. Compare implementation to requirements (not only to existing tests).
4. Flag missing functionality, incorrect behavior, incomplete wiring, dead code, wrong assumptions, contract mismatches, and regressions.
5. Note if behavior lacks adequate tests; recommend tests the implementer must add.
6. Use test output to corroborate — failing tests are automatic FAIL.

Return ONLY JSON (no markdown fences):
{{
  "requirements_checked": ["short bullet of each requirement you evaluated"],
  "requirements_satisfied": true | false,
  "missing_requirements": ["..."],
  "implementation_issues": ["..."],
  "tests_run": null,
  "tests_passed": false,
  "tests_failed": null,
  "regression_findings": ["..."],
  "final_verdict": "PASS" | "FAIL",
  "summary": "one paragraph"
}}

Rules for final_verdict:
- PASS only if requirements are satisfied, no unresolved issues, tests passed (when provided), and changes fit Swify backend contracts.
- FAIL if anything is missing, wrong, untested critical behavior, or tests failed.
"""


def build_mission_verify_fix_prompt(
    mission: Mission,
    goal: str,
    test_result: TestResult | None,
    *,
    verification_feedback: str = "",
) -> str:
    allowed = ", ".join(mission.allowed_paths)
    test_section = "No automated test result in this cycle."
    if test_result is not None:
        test_section = f"""## Verification command
{test_result.command}

## Last exit code
{test_result.exit_code}

## stdout
```
{test_result.stdout}
```

## stderr
```
{test_result.stderr}
```"""
    verification_section = verification_feedback.strip() or "(no structured verification findings)"
    return f"""# Swify mission verification fix (same worktree/branch)

Implementation or independent verification failed. Fix the code and tests until requirements are met and verification passes.

## Run goal
{goal}

## Mission
ID: {mission.id}
Title: {mission.title}
Objective: {mission.description}

## Acceptance criteria
{mission.acceptance_criteria or "(none)"}

## Independent verification findings (must all be resolved)
{verification_section}

{test_section}

## Writable paths ONLY
{allowed}

## Hard restrictions
- Do NOT modify: apps/, apps/desktop/, orchestrator/, .git/, .env*, repository-root files
- Stay in this worktree; do not start a new branch
- Add or update tests when behavior is not adequately covered

Re-run mentally against the mission requirements after fixing. The orchestrator will verify again.

If stderr mentions SWIFY_ENV_MISMATCH, stop — that is a worktree/Python environment issue, not application logic.
"""


def build_reviewer_prompt(goal: str, diff: str, missions: list[Mission]) -> str:
    mission_lines = "\n".join(f"- {m.id}: {m.title}" for m in missions)
    return f"""# Swify final review (READ ONLY)

You are the Reviewer. Do NOT modify any files. Inspect the integrated diff and respond with JSON only.

## Goal
{goal}

## Missions
{mission_lines}

## Integrated diff
```diff
{diff[-50000:]}
```

## Checklist
- Architecture fit for Swify backend
- API contracts and schemas
- Tests present and meaningful
- Security (no secrets, safe input handling)
- No changes under apps/, orchestrator/, .env*
- Documentation updates when behavior changes

Return ONLY JSON:
{{
  "status": "approved" | "changes_required",
  "issues": [{{"severity": "critical"|"major"|"minor", "file": "path", "description": "..."}}],
  "summary": "one paragraph"
}}
"""


def build_fix_prompt(goal: str, diff: str, review, missions: list[Mission]) -> str:
    issues = "\n".join(
        f"- [{i.severity.value}] {i.file}: {i.description}" for i in review.issues
    )
    return f"""# Swify review fix mission

## Goal
{goal}

## Reviewer summary
{review.summary}

## Issues to address
{issues}

## Current integrated diff (context)
```diff
{diff[-30000:]}
```

Writable paths ONLY: backend/, shared/, docs/
Do NOT modify apps/, orchestrator/, .git/, .env*

Implement fixes, then ensure `cd backend && .venv/bin/pytest -q` passes.
"""


def build_integration_fix_prompt(
    goal: str,
    merge_output: str,
    conflicting_files: list[str],
    merge_status: str,
    missions: list[Mission],
) -> str:
    files = ", ".join(conflicting_files) or "(see merge output)"
    return f"""# Swify integration merge conflict resolution

## Goal
{goal}

## Conflicting files
{files}

## Git status (integration worktree)
```
{merge_status[-8000:]}
```

## Git merge output
```
{merge_output[-12000:]}
```

Resolve merge conflicts in the integration branch worktree.
Writable paths ONLY: backend/, shared/, docs/
Do NOT modify apps/, orchestrator/, .git/, .env*

After resolution, ensure tests pass: cd backend && .venv/bin/pytest -q
"""
