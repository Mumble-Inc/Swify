# Swify Backend

Python **FastAPI** service for the Swify tutoring loop:

**OBSERVE → UNDERSTAND → GUIDE → USER ACTION → VERIFY → NEXT STEP**

The desktop client integrates via **REST** (`/api/v1/...`) and **WebSocket** (`/ws/{session_id}`). AI/screen understanding is behind interfaces with **stub** implementations for now.

## Requirements

- Python 3.11+
- No API keys or paid services for the MVP

## Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Optional environment variables (prefix `SWIFY_`):

| Variable | Default | Purpose |
|----------|---------|---------|
| `SWIFY_DATABASE_URL` | `sqlite:///./swify.db` | SQLite database file |
| `SWIFY_CORS_ORIGINS` | Tauri dev origins | CORS for desktop app |
| `SWIFY_DEBUG` | `false` | Debug mode |

## Run locally

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Health: `GET http://127.0.0.1:8000/health`
- OpenAPI: `http://127.0.0.1:8000/docs`

## Tests

```bash
cd backend
source .venv/bin/activate
pytest
```

## REST API

### `GET /health`

**Response** (`HealthResponse`):

```json
{ "status": "ok", "service": "swify-backend", "version": "0.1.0" }
```

### Sessions

| Method | Path | Request | Response |
|--------|------|---------|----------|
| `POST` | `/api/v1/sessions` | `CreateSessionRequest`: `{ "metadata": {} }` | **201** `Session` |
| `GET` | `/api/v1/sessions/{session_id}` | — | `Session` |
| `DELETE` | `/api/v1/sessions/{session_id}` | — | **204** empty |

`Session`: `{ "id": string, "created_at": ISO datetime, "metadata": object }`

### Tasks

| Method | Path | Request | Response |
|--------|------|---------|----------|
| `POST` | `/api/v1/tasks` | `CreateTaskRequest`: `{ "session_id", "goal" }` (goal 1–2000 chars) | **201** `TaskState` |
| `GET` | `/api/v1/tasks/{task_id}` | — | `TaskState` |
| `POST` | `/api/v1/tasks/{task_id}/start` | — | `TaskState` |
| `POST` | `/api/v1/tasks/{task_id}/events` | `IngestEventRequest`: `{ "event": UserActionEvent }` | `TaskState` |
| `POST` | `/api/v1/tasks/{task_id}/verify` | `VerifyTaskRequest`: `{ "verification": VerificationRequest }` | `VerificationResult` |
| `POST` | `/api/v1/tasks/{task_id}/advance` | — | `TaskState` |

**`TaskState`:** `{ "task_id", "session_id", "goal", "status", "current_step_id"?, "steps", "updated_at" }`

**`status` (task):** `created` | `running` | `waiting_for_user` | `verifying` | `completed` | `failed` | `cancelled`

**`TaskStep`:** `{ "id", "index", "title", "description", "status", "guidance"? }`

**`status` (step):** `pending` | `active` | `waiting_for_user` | `verifying` | `completed` | `skipped`

**`UserActionEvent`:** `{ "type": "click"|"type"|"key"|"scroll"|"custom", "step_id"?, "payload": object, "occurred_at": ISO datetime }`

**`VerificationRequest`:** `{ "step_id", "context": object }`

**`VerificationResult`:** `{ "step_id", "status": "passed"|"failed"|"inconclusive", "message", "details": object }`

**`GuidanceInstruction`** (in `steps[].guidance` and WS `guide` payload):

```json
{
  "type": "guide",
  "step_id": "step-1",
  "instruction": "Click the search box",
  "target": { "x": 420, "y": 310, "width": 180, "height": 45 },
  "action": "click",
  "wait_for": "user_action"
}
```

Errors: **400/404** with body `{ "detail": string }`.

### Examples

```json
POST /api/v1/tasks
{ "session_id": "session-abc", "goal": "Show me how to search Google" }
```

```json
POST /api/v1/tasks/{task_id}/events
{
  "event": {
    "type": "click",
    "step_id": "step-1",
    "payload": { "x": 100, "y": 200 }
  }
}
```

```json
POST /api/v1/tasks/{task_id}/verify
{ "verification": { "step_id": "step-1", "context": {} } }
```

### Server-injected verification context

Clients send only `step_id` and optional `context` fields they control (e.g. `search_submitted`, `simulate_failure` for tests).

Before calling the verifier, the backend **merges** into `verification.context`:

| Field | Source | Purpose |
|-------|--------|---------|
| `events` | All persisted `user_action` records for the task | Deterministic verification |
| `goal` | Task goal string | Scenario routing |
| `scenario` | Derived from goal (`google_search` when goal contains both “google” and “search”, else `null`) | Selects Google-specific rules |

Do not depend on sending `events` or `goal` from the client; the server overwrites/supplies them on each verify call.

Failed verification sets the current step back to **`active`** and the task to **`waiting_for_user`** so the client can retry.

## WebSocket

**Connect:** `ws://127.0.0.1:8000/ws/{session_id}` (session must exist via REST).

Invalid session: connection closed with code **4404**.

### Server → client envelope (`WsEnvelope`)

Every server message uses:

```json
{
  "type": "<server_event_type>",
  "session_id": "session-abc",
  "task_id": "task-xyz",
  "payload": {},
  "timestamp": "2026-01-01T00:00:00+00:00"
}
```

`session_id` / `task_id` may be omitted when not applicable.

| `type` | When | `payload` |
|--------|------|-----------|
| `session_started` | WS connected | `{}` |
| `task_started` | Step activated (includes first step on `/start`) | Full **`TaskState`** JSON |
| `guide` | Overlay instruction for active step | **`GuidanceInstruction`** fields |
| `waiting_for_user` | Backend waiting for user | `{ "step_id" }` or `{ "received": true, "event_type": "click" }` after ingesting an action |
| `screen_ready` | Ack after client `screen_ready` | `{ "ready": true }` |
| `overlay_ready` | Ack after client `overlay_ready` | `{ "ready": true }` |
| `verification_started` | Verify begun | `{ "step_id" }` |
| `verification_result` | Verify finished | **`VerificationResult`** fields |
| `step_completed` | Step passed verification | `{ "step_id" }` |
| `next_step` | About to activate next step | `{ "step_id" }` (upcoming) |
| `task_completed` | No more steps | Full **`TaskState`** JSON |
| `error` | Bad client message | `{ "message": string }` |

There is **no** separate `task_state` event; use `task_started` / `task_completed` or `GET /api/v1/tasks/{task_id}`.

### Client → server

Not wrapped in `WsEnvelope`. Send:

```json
{
  "type": "<client_event_type>",
  "task_id": "task-abc",
  "payload": {}
}
```

| `type` | `task_id` | `payload` |
|--------|-----------|-----------|
| `screen_ready` | optional | optional context |
| `overlay_ready` | optional | optional context |
| `user_action` | **required** | `{ "step_id"?, "action_type": "click", ... }` |
| `action_completed` | **required** | same as `user_action` |
| `verification_request` | **required** | `{ "step_id", "context"? }` |

Example:

```json
{
  "type": "user_action",
  "task_id": "task-abc",
  "payload": { "step_id": "step-1", "action_type": "click" }
}
```

## Frontend integration checklist

1. `POST /api/v1/sessions` → keep `session_id`
2. Open WebSocket `/ws/{session_id}`
3. `POST /api/v1/tasks` with goal
4. `POST /api/v1/tasks/{id}/start` → listen for `task_started`, `guide`, `waiting_for_user`
5. Render `guide` payload (bounds + instruction)
6. Send `user_action` (WS or `POST .../events`)
7. `POST .../verify` or WS `verification_request`
8. `POST .../advance` after verification passes
9. Handle `task_completed`

## AI layer

Routing: `app/ai/router.py` → `bundle_for_goal(goal)`.

| Goal | Implementations |
|------|-----------------|
| Contains **google** and **search** | `app/ai/deterministic/google_search.py` |
| All other goals | `app/ai/stubs.py` (generic single-step stub) |

Swap or extend routing in `router.py` without changing HTTP/WS routes.

### Google search demo (`Show me how to search Google`)

1. **step-1:** guide → click search box → record `click`/`type` → verify → advance  
2. **step-2:** guide → submit search (`key` with Enter/Return, or `payload.action=submit_search`) → verify → advance → **task completed**

`TaskService` selects the AI bundle per task **goal**, calls `ScreenUnderstanding` on **guide** and **verify**, and enriches verification context via `app/ai/verification_context.py`.

## Layout

```
backend/
  app/
    api/          # HTTP routes
    ai/           # Protocols + stubs
    services/     # Session/task orchestration
    schemas/      # Pydantic contracts
    storage/      # SQLite
    ws/           # WebSocket manager + routes
  tests/
```

Ownership: **backend workstream**. Do not put product logic in `orchestrator/` or `apps/desktop/`.
