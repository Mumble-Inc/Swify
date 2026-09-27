# Decisions

Recorded architectural and product choices for Swify.

## Teaching over automation

**Decision:** Swify is initially a **teaching system**, not an automation system.

**Rationale:** Users learn durable skills; Swify highlights and waits rather than clicking on their behalf. Reduces trust, safety, and ToS concerns while matching the product vision.

**Status:** Accepted (initial MVP)

---

## Desktop first

**Decision:** **Desktop** is the first platform.

**Rationale:** Screen observation and system-wide overlay require desktop OS integration. Mobile and web are out of scope until the core loop is proven on desktop.

**Status:** Accepted (initial MVP)

---

## Local AI first

**Decision:** **Local AI** is preferred initially to keep the prototype at **zero cost**.

**Rationale:** Avoids API spend and data egress during PoC; tradeoffs include model size and hardware requirements. Cloud or hybrid models can be revisited after the overlay and verification loop work.

**Status:** Accepted (initial MVP)

---

## Orchestrator v2: control plane + ECC/Cursor harness

**Decision:** Replace the single-run LangGraph local dashboard with a **multi-agent control center**. Swify owns decomposition, worktrees, dependencies, policy, and monitoring; **ECC + Cursor Agent CLI** own implementation workflows.

**Rationale:** Parallel missions need isolated worktrees and real harness sessions, not one in-process planner/implementer graph.

**Status:** Accepted (orchestrator v2)

---

## Separate reasoning and rendering

**Decision:** **AI reasoning** and **visual rendering** must remain **separate**.

**Rationale:** Enables parallel development, clearer testing, and swapping models or overlay engines without cross-contamination. Aligns with modular repo layout (`shared/` contracts, isolated `apps/desktop` overlay vs backend AI).

**Status:** Accepted (initial MVP)

---

## Orchestrator separate from product

**Decision:** The **`orchestrator/`** package is **development tooling** for building Swify, not part of the shipped application.

**Rationale:** Keeps LangGraph-based automation, repo mutation, and agent loops out of desktop/backend runtime paths. Reduces coupling and avoids shipping build-time AI to end users.

**Status:** Accepted (initial MVP)

---

## Build orchestrator v1 graph

**Decision:** The build orchestrator uses a **minimal LangGraph** with one generic worker (plan / implement / review prompts), **Pydantic** state models, and explicit **verify → review → retry** routing.

**Rationale:** Delivers an end-to-end dev loop without multiple specialized agents or heavy frameworks. Graph nodes stay free of provider-specific logic.

**Status:** Accepted (orchestrator v1)

---

## LLM provider abstraction (orchestrator)

**Decision:** Orchestrator LLM access goes through **`LLMProvider`** with **`StubLLMProvider`** (tests/dry runs) and **`OllamaProvider`** (local v1). No provider is hardcoded in graph nodes.

**Rationale:** Matches local-AI-first product direction; keeps CI cheap and allows swapping providers later.

**Status:** Accepted (orchestrator v1)

---

## Structured file edits and optional verification

**Decision:** Implementation changes use **`{path, content}`** edits validated by the workspace sandbox. Verification commands are **opt-in**; when none are configured, verify reports **skipped** rather than success.

**Rationale:** Safe, auditable repo mutations; avoids fake “green” tests during early development.

**Status:** Accepted (orchestrator v1)

---

## Backend API v1 (tutoring loop)

**Decision:** Ship a **FastAPI** backend with versioned REST (`/api/v1`) and **WebSocket** (`/ws/{session_id}`), structured Pydantic contracts, and **stub** AI components behind protocols.

**Rationale:** Lets frontend and backend workstreams integrate on stable messages (`guide`, `TaskState`, `verification_result`) without coupling to model vendors. SQLite is sufficient for MVP persistence.

**Details:** `backend/README.md`, `docs/ARCHITECTURE.md` (backend section).

**Status:** Accepted (backend MVP, branch `backend/Sai`)

---

## Parallel workstreams (frontend / backend)

**Decision:** **Frontend** owns `apps/desktop/` (Tauri/React/overlay). **Backend** owns `backend/` and API contracts documented in `shared/README.md`.

**Rationale:** Independent development per `AGENTS.md`; orchestrator remains dev-only and must not implement product features.

**Status:** Accepted
