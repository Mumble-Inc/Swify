# Swify

Swify is an AI computer tutor for macOS.

You describe what you want to do. Swify observes the screen, identifies the next control, highlights it, waits for you to act, verifies that you did, and continues. It never clicks, types, or operates the computer for you.

## Core loop

OBSERVE → UNDERSTAND → IDENTIFY → GUIDE → YOU ACT → VERIFY → NEXT STEP

There is one state machine: `backend/app/services/lifecycle.py`. The desktop client reports observations and draws what it is told. It has no advance endpoint and no local step counter.

## Current MVP

Safari visible → ⌘⇧Space → “Use Google to find information”.

Swify highlights Safari’s address bar, waits for you to click it, verifies focus, then teaches the next step (type the URL, then the search box, then the query).

Canonical release artifact after `npx tauri build --bundles app`:

```
frontend/src-tauri/target/release/bundle/macos/Swify.app
```

Bundle identifier: `com.swify.app`. Signing is ad-hoc (`signingIdentity: "-"`). macOS TCC (Accessibility, Screen Recording) is keyed to that binary’s CDHash, so a rebuild is a new permission identity.

## Repository layout

| Path | What it is |
|---|---|
| `frontend/` | Product desktop app: Tauri 2 + React + TypeScript. Overlay, command bar, capture, Accessibility, permissions. |
| `frontend/src-tauri/` | Rust shell. Windows, Accessibility tree, screen capture, TCC state, bundled FastAPI process. |
| `backend/` | Product tutoring API: FastAPI. Plan, ground, verify, advance. |
| `docs/` | Architecture, decisions, status. |
| `orchestrator/` | Local multi-agent control plane for development. **Not** part of the product runtime. |
| `apps/desktop/` | Earlier Tauri scaffold. Not the shipping app; `frontend/` is. |
| `shared/` | Notes on the client/server boundary. Runtime contracts live in `backend/app/schemas/` and `frontend/src/api/types.ts`. |

## Stack

| Layer | Owns | Must not own |
|---|---|---|
| React (`frontend/src`) | Overlay, command bar, visual state | Task progression |
| Tauri/Rust (`frontend/src-tauri`) | Accessibility, capture, permissions, windows, launching the tutoring process | Teaching decisions |
| FastAPI (`backend/`) | Task/step lifecycle, planning, grounding, verification | Overlay drawing |

### Desktop windows

- `overlay` — display-sized, click-through, always-on-top. Draws highlights and instruction cards.
- `command` — compact, focusable. ⌘⇧Space.

### Backend surface

- `GET /health`
- `POST /api/v1/sessions`
- `POST /api/v1/lessons` — start a lesson with a goal and one observation
- `GET /api/v1/lessons/{task_id}`
- `WS /ws/{session_id}` — client sends `observation` / `cancel`; server sends `guide`, `verification`, `step_completed`, `task_completed`, `task_failed`, `observation_request`

The bundled app starts uvicorn on `127.0.0.1:18765`. `tauri dev` reuses a process already on that port, or starts one from `backend/.venv`.

### Planning and grounding

Browser search and “open this site” are deterministic from the goal plus the live Accessibility tree. Other goals may call a text model, which may only name labels that tree actually reported. There is no canned demo-script fallback.

Targets: `CANDIDATES → EVIDENCE → SCORING → AUTHORITATIVE WINNER`. Accessibility first; a vision model only when that tree cannot answer and a frame exists. No invented rectangles.

Verification is step-specific Accessibility evidence (for example address-bar focus), not “did Google load?”. A step advances exactly once under a per-task lock.

### Coordinates

Targets are **logical global** points (macOS Accessibility space, virtual-screen origin). Named transforms: `backend/app/domain/coordinates.py`, `frontend/src/lib/coordinates.ts`. The overlay subtracts the display origin; it never divides by `devicePixelRatio`.

## Run

### Desktop (product)

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

cd ../frontend
npm install
npm run tauri dev
```

⌘⇧Space opens the command bar.

### Backend only (optional)

The app starts the tutoring process itself. For a standalone server:

```sh
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Health: `http://127.0.0.1:8000/health` — OpenAPI: `http://127.0.0.1:8000/docs`

### Release app

```sh
cd frontend
npx tauri build --bundles app
```

Produces `frontend/src-tauri/target/release/bundle/macos/Swify.app`. `npm run bundle-backend` copies `backend/app` and pip-installs deps into `src-tauri/resources/` before the Vite build.

## Environment

Never commit `.env` files.

| Variable | Where | Purpose |
|---|---|---|
| `SWIFY_OPENROUTER_API_KEY` or `OPENROUTER_API_KEY` | `backend/.env` | Optional. Model-assisted plans and visual grounding when Accessibility cannot describe a window. Browser search works without it. |
| `SWIFY_DEBUG` | `backend/.env` | Optional. Enables lesson diagnostics. |
| `SWIFY_CORS_ORIGINS` | `backend/.env` | Optional override. Defaults include Vite and Tauri webview origins. |
| `VITE_SWIFY_API_URL` | `frontend/.env` | Browser-only. Defaults to `http://127.0.0.1:8000`. The bundled app asks Tauri for the URL (`18765`). |

See `frontend/.env.example`.

## Permissions

- **Accessibility** — identify controls and confirm steps.
- **Screen Recording** — used only when Accessibility cannot describe the frontmost window.

Both are first-class product states. The command bar offers recovery (open System Settings). Ad-hoc signing means each rebuild may need the toggles granted again for that CDHash.

## Tests

```sh
./scripts/e2e-smoke.sh          # backend pytest + live HTTP lesson smoke
./scripts/e2e-smoke.sh --all    # above + frontend npm test + cargo test

cd backend && pytest
cd frontend && npm test
cd frontend/src-tauri && cargo test
```

Backend: lifecycle, planner, grounding, verification, coordinates, API. Frontend: coordinate and placement unit tests. The smoke script starts a temporary uvicorn on `18767` (override with `SWIFY_SMOKE_PORT`) and asserts an IRCTC-on-Safari lesson reaches guidance without the old Safari rejection copy.

## Known constraints

- macOS 13+ only in this build. No Windows/Linux product shell.
- No voice, accounts, or billing.
- Teach, don’t operate — Swify never drives the UI for you.
- `frontmost_app()` currently skips Swify and falls back to the menu-bar owner so the command bar taking focus does not empty the Accessibility tree. Session-scoped target-app pinning is still incomplete.
- Nested `backend/README.md` / `frontend/README.md` used to describe a deleted tasks/voice API. This file is the source of truth.

## Docs

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — ownership, observation, grounding, verification, coordinates
- [docs/DECISIONS.md](docs/DECISIONS.md) — why
- [docs/STATUS.md](docs/STATUS.md) — what works
- [AGENTS.md](AGENTS.md) — contributor rules
- [orchestrator/README.md](orchestrator/README.md) — internal agent control plane
