# Swify Agent Control Center

Local **multi-agent control plane** for Swify backend/AI work. Swify decomposes a high-level goal into missions, creates **isolated Git worktrees**, and runs **real Cursor Agent CLI** sessions with **ECC-aligned prompts** (skills/agents in-repo when `.cursor/` is installed).

This package is **not** part of the Swify product runtime. It does not ship to end users and must not be imported by `frontend`, `backend`, or `shared`. The orchestrator reads and modifies the repo as an external operator.

## Architecture

```text
Goal
  → mission decomposition (control/planner.py)
  → dependency graph (control/deps.py)
  → git worktree per mission (worktrees/manager.py)
  → Cursor Agent CLI harness (harness/cursor_agent.py)
  → path policy + pytest verification (control/policy.py, mission_runner.py)
  → integration summary
```

**Swify is the control plane.** ECC + Cursor are the coding engine.

## Migration map (v1 → v2)

| Action | Items |
|--------|--------|
| **KEEP** | `config.py`, `events.py`, `tools/path_policy.py`, `agents/scope.py`, `agents/repo_context.py`, `ui/runtime_config.py`, `llm/` (optional future planner LLM) |
| **REWORK** | `ui/server.py`, `ui/cli.py`, `web/`, `cli.py` |
| **REPLACE** | Single-run LangGraph UI (`ui/run_manager`, old dashboard) → `control/*` |
| **DELETE** | Embedded terminal UI, old run manager, legacy UI API tests |
| **LEGACY (unused primary)** | `graph/`, `runner.py` — retained temporarily; not used by control center |

## Path policy

Writable: `backend/`, `shared/`, `docs/`

Protected: `apps/`, `apps/desktop/`, `orchestrator/`, `.git/`, `.env*`, repository-root files

Enforced in `control/policy.py` after each mission (git diff), not only via prompts.

## Setup

```bash
cd orchestrator
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Install **Cursor Agent CLI** (`agent` on PATH, or set `SWIFY_CURSOR_AGENT_BIN`). Authenticate:

```bash
agent login
```

Optional: install ECC into the Swify repo for Cursor:

```bash
npx ecc-universal@2.2.2 install --profile minimal --target cursor
```

Build UI:

```bash
cd web && npm install && npm run build
```

## Start control center

```bash
swify-orchestrator ui
# http://127.0.0.1:4173
```

## Settings

- **Model** — shared by all agents (Cursor `--model`)
- **Max concurrent agents** — default 3
- Secrets stay in process memory / Cursor login — never written to `data/control_runs.json`

## Worktrees

```text
.worktrees/<run-id>/<mission-id>/
```

Branches: `swify/<run-id>/<mission-id>`

## Smoke test (real harness)

1. Start UI server.
2. Use default milestone goal (session state endpoint + tests).
3. Confirm two missions appear and enter `RUNNING` (requires `agent login`).
4. Inspect mission logs via **Open agent** → Live output.

```bash
curl -s http://127.0.0.1:4173/api/health
```

## Tests

```bash
pytest
```

Harness integration tests mock `run_cursor_agent_async`. Real agent smoke is manual (see above).
