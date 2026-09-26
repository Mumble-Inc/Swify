# Swify AI build orchestrator

Development tooling that will automate **building Swify itself**: planning work, delegating implementation, running tests, reviewing diffs, and iterating against this repository.

This package is **not** part of the Swify product runtime. It does not ship to end users and must not be imported by `apps/desktop`, `backend`, or `shared`. The orchestrator reads and modifies the repo as an external operator.

## Planned capabilities

Using **LangGraph** (future), the orchestrator will coordinate a loop such as:

1. **Plan** — break a goal into tasks aligned with repo layout and docs
2. **Delegate** — assign implementation steps to specialized agents
3. **Execute** — apply changes via controlled tools (filesystem, git, test runners)
4. **Verify** — run tests and checks
5. **Review** — inspect diffs for scope, safety, and conventions
6. **Iterate** — retry or refine until acceptance criteria are met

## Directory layout

| Path | Purpose |
|------|---------|
| `agents/` | Agent definitions, prompts, and roles (planner, implementer, reviewer, etc.) |
| `tools/` | Tool interfaces the graph can call (repo, shell, test, lint—bounded and auditable) |
| `graph/` | LangGraph workflow definition, nodes, edges, and compilation entrypoints |
| `state/` | Shared graph state schemas and reducers (task queue, context, run metadata) |

## Isolation rules

- No imports from Swify application packages into product code paths.
- Orchestrator may depend on the monorepo root as its **workspace target**, not as a library.
- Secrets and API keys stay in environment configuration; never commit them.
- Add dependencies only when implementation starts; keep the graph testable in isolation.

## Status

**Scaffold only.** No LangGraph graph, agents, tools, or dependencies are implemented yet.

When implementation begins, prefer a dedicated `pyproject.toml` in this directory and document setup here.
