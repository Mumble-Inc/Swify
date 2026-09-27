# Architecture

Swify is a desktop teaching system that combines screen understanding, visual guidance, and task planning. Components are separated so AI, rendering, and platform code can evolve independently.

## Desktop application

The primary client runs on the user’s machine as a **Tauri + React + TypeScript** app. It hosts the UI shell, connects to the backend over **WebSocket**, and coordinates capture, overlay, and user-facing flows. Platform-specific APIs (window management, permissions, native overlay hooks) stay behind clear boundaries so non-desktop targets can be added later without rewriting core logic.

## Screen capture

A capture pipeline samples the display (full screen or focused region) on a schedule or on demand. Output is fed to understanding and verification modules. Capture must be efficient, respect user privacy, and avoid blocking the main UI thread. Implementation details are platform-specific and isolated from AI and overlay code.

## Overlay / visual teaching layer

A **transparent desktop overlay** draws guidance on top of other applications: highlights, arrows, labels, and step indicators. This layer is presentation-only; it receives targets and styles from higher-level orchestration and does not perform AI inference. Teaching UX (wait for user, animate, dismiss) lives here or in adjacent desktop modules—not in the backend AI stack.

## AI screen understanding

Models (initially **local**) interpret screenshots or derived features to detect UI elements, text, and layout relevant to the user’s goal. This module outputs structured hypotheses (e.g., bounding regions, roles, confidence)—not direct mouse automation. Reasoning stays separate from overlay rendering and from raw capture drivers.

## Task planner

Given a natural-language goal, the planner breaks work into steps aligned with the core loop: observe → understand → guide → user action → verify → next step. It maintains session state, current step, and success criteria. The planner coordinates calls to understanding, target selection, and verification; it does not draw on screen.

## Target selection

From understanding output and the active step, target selection chooses the UI element to highlight next (e.g., the Google search box). It resolves ambiguity, applies constraints from the plan, and passes geometry and metadata to the overlay layer.

## Verification

After the user acts, verification compares new screen state (and optional signals) against the step’s expected outcome. Success advances the plan; failure triggers re-guidance or clarification. Verification reuses capture and understanding where possible but encodes step-specific rules separately from generic detection.

## Voice interface

Optional **voice** input and output allow hands-busy or accessibility-friendly tutoring. Speech is translated to intents for the planner and responses for the user; it is an interface adapter, not a replacement for visual guidance on desktop.

## Backend / API

**Python + FastAPI** (`backend/`) hosts session management, task/step state, structured guidance, verification, and **WebSocket** events for the desktop client.

## Orchestrator control plane (development)

`orchestrator/` provides a **local Agent Control Center** (FastAPI + React) that is separate from the product runtime. It decomposes goals into parallel **missions**, each in its own **Git worktree**, executed by the **Cursor Agent CLI** with **ECC**-aligned prompts. Swify enforces path policy and verification; ECC/Cursor provide coding workflows. See `orchestrator/README.md`.

| Concern | Location |
|---------|----------|
| REST (`/api/v1/...`) | Sessions, tasks, events, verify, advance |
| WebSocket (`/ws/{session_id}`) | `guide`, `verification_result`, lifecycle events |
| Contracts | Pydantic models in `backend/app/schemas/` |
| AI (future) | `app/ai/protocols.py` — stubs in `app/ai/stubs.py` |
| Persistence (MVP) | SQLite (`SWIFY_DATABASE_URL`) |

The desktop app renders guidance; the backend owns **meaning** (steps, targets, verification). See `backend/README.md` and `shared/README.md` for the frontend integration boundary.

Authentication, rate limiting, and production deployment are out of scope for the current MVP.

## Frontend / backend boundary

- **Frontend (`apps/desktop/`):** overlay UI, WebSocket client, user action capture, optional screen capture hooks.
- **Backend (`backend/`):** task loop orchestration, structured `GuidanceInstruction`, verification results.
- **Not in runtime path:** `orchestrator/` (repo build tooling only).

## Data flow (high level)

```
User goal → Task planner
              ↓
Screen capture → AI understanding → Target selection → Overlay (guide)
              ↓
User action → Screen capture → Verification → Task planner (next step)
```

Voice and backend services attach at planner and session boundaries without coupling to overlay drawing or platform capture internals.
