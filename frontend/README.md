# Swify frontend

Tauri + React + TypeScript desktop client. The launch window is a transparent, borderless, always-on-top, click-through overlay on the primary display. `guide` payloads from the backend (`target.x/y/width/height`) are drawn in that window’s coordinate space.

**Activation:** `Command+Shift+Space` opens the goal input (see `src/lib/activationConfig.ts`). **Space** (global, only while a task is active) marks the current step complete. The client talks to the Python backend over REST and WebSocket — use a backend build with the conversational tutor (e.g. `backend/Sai-2`) so natural phrases like “How do I Google something?” normalize to the Google Search scenario.

## Backend connection

| Setting | Default | Purpose |
|---------|---------|---------|
| `VITE_SWIFY_API_URL` | `http://127.0.0.1:8000` | REST base URL; WebSocket uses the same host (`ws://…/ws/{session_id}`) |

**API contract (source of truth):** [`../backend/README.md`](../backend/README.md) — sessions, tasks, `guide` payloads, WebSocket message types.

**Integration boundary:** [`../shared/README.md`](../shared/README.md)

## Prerequisites

- Node.js 18+
- Rust (for Tauri)
- Backend running locally (see [`../backend/README.md`](../backend/README.md))

## Setup

```bash
cd frontend
npm install
cp .env.example .env   # optional; defaults work for local dev
```

## Run

Terminal 1 — backend:

```bash
cd backend
# activate venv, then:
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Terminal 2 — desktop (Vite dev server on port **1420**, allowed by backend CORS):

```bash
cd frontend
npm run tauri dev
```

Browser-only UI (no Tauri shell):

```bash
npm run dev
```

## Layout

```
frontend/
  src/           # React UI, overlay, api clients (rest.ts, ws.ts)
  src-tauri/     # Tauri shell (Windows/macOS/Linux)
```

Do not put AI or task orchestration logic here — consume structured `guide`, `TaskState`, and `verification_result` from the backend only.
