# Swify Backend

Python **FastAPI** service for the Swify tutoring loop:

**OBSERVE → UNDERSTAND → GUIDE → USER ACTION → VERIFY → NEXT STEP**

The desktop client integrates via **REST** (`/api/v1/...`) and **WebSocket** (`/ws/{session_id}`). Tutoring is **scenario-based** (`app/ai/scenarios/registry.py`): each goal resolves to a bundle of `ScreenUnderstanding`, `TargetGrounding`, `TaskPlanner`, `GuidanceGenerator`, and `Verifier`. Google Search is the deterministic reference scenario; generic and IRCTC scaffolds avoid fabricated coordinates.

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
| `SWIFY_VLM_PROVIDER` | _(empty)_ | `openrouter` or `mock` for vision screen understanding |
| `SWIFY_VLM_MODEL` | `qwen/qwen3.8-27b:free` | Primary OpenRouter vision model id (free tier) |
| `SWIFY_VLM_FREE_FALLBACKS` | _(empty)_ | Optional comma-separated free model ids; when unset, fallbacks are discovered from OpenRouter |
| `OPENROUTER_API_KEY` | _(env)_ | Required when `SWIFY_VLM_PROVIDER=openrouter` |
| `SWIFY_TUTOR_PROVIDER` | `heuristic` | `heuristic`, `openrouter`, or `off` (skip normalization) |
| `SWIFY_TUTOR_MODEL` | `openrouter/free` | Text model for tutor when `SWIFY_TUTOR_PROVIDER=openrouter` |
| `SWIFY_FRAMES_DIR` | `~/.swify/frames` | Shared PNG directory for desktop capture → `frame_ref` (see `docs/LIVE_SCREEN_FRAME_TRANSFER.md`) |

Natural-language goals (REST `POST /api/v1/tasks` and voice final transcripts) pass through the **conversational tutor** first: a short `tutor_response` on `TaskState` plus a normalized `goal` for `bundle_for_goal` / planners. Vague requests (e.g. `"help"`) return HTTP 400 with a clarification message instead of creating a task.

### Free VLM discovery and rate-limit fallback

When `SWIFY_VLM_PROVIDER=openrouter`, Swify tries **only free** vision models (OpenRouter catalog: `pricing.prompt` and `pricing.completion` are `0`, and `architecture.input_modalities` includes `image`). Nothing in this path switches to paid models on HTTP 402.

**Fallback order**

1. `SWIFY_VLM_MODEL` (configured primary)
2. If `SWIFY_VLM_FREE_FALLBACKS` is set: each listed id in order (deduped).
3. If unset: other free image-capable models from `GET https://openrouter.ai/api/v1/models` (cached in memory for 5 minutes; not written to disk).
4. Discovered lists keep explicit model ids first and put **`openrouter/free`** last — OpenRouter’s free router that picks an available free model with image support when explicit ids are rate-limited.

**HTTP handling (per model, same screenshot bytes each time)**

| Status | Behavior |
|--------|----------|
| 429 | Next free candidate immediately (no retry on the same model) |
| 402 | Next free candidate (never a paid model) |
| 403 / 404 | Mark unavailable for this request; next candidate |
| 5xx | One bounded retry on the same model, then next candidate |

Structured logs use the `[vlm]` prefix (`trying`, `429 rate limited`, `success`, etc.). API keys are never logged.

If every OpenRouter candidate fails, `analyze_screen` returns `[]` and the existing pipeline continues: **heuristic vision → scenario fallback**. The live harness (`strict_http_errors=True`) raises with a full attempt trace instead.

**Explicit fallbacks example**

```bash
export SWIFY_VLM_FREE_FALLBACKS=qwen/qwen3.8-27b:free,google/gemma-4-31b-it:free,openrouter/free
```

When this variable is **unset**, discovery from the public models API is preferred so the list tracks what OpenRouter currently offers.

### Live VLM harness (debug)

From `backend/`, run a real screenshot through the same VLM → `VlmScreenUnderstanding` → scenario `SemanticTargetGrounding` → `GuidanceInstruction` path as the app (no HTTP server):

```bash
cd backend
export SWIFY_VLM_PROVIDER=openrouter
export SWIFY_VLM_MODEL=qwen/qwen3.8-27b:free
export OPENROUTER_API_KEY=your-key-here
python examples/live_vlm_test.py \
  --image /absolute/path/to/screenshot.png \
  --goal "Teach me how to search Google"
```

Optional: `--step-title`, `--step-description`, `--json` for machine-readable output. The harness prints a **VLM attempt trace** (model, HTTP status, next model, final failure). Exit code `2` means warnings (e.g. no VLM elements or no grounded bounds). Use `SWIFY_VLM_PROVIDER=mock` for offline checks.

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
| `POST` | `/api/v1/tasks/{task_id}/screen` | `ScreenObservationRequest`: `{ "screen": ScreenCaptureMeta, "refresh_guide"?: bool }` | `TaskState` (updates `screen`; optional reguide) |

### Voice (hotkey → transcript → task)

Session-scoped; no `task_id` required.

| Method | Path | Request | Response |
|--------|------|---------|----------|
| `POST` | `/api/v1/sessions/{session_id}/voice/recording` | `{ "recording": true\|false }` | `{ "recording": bool }` + WS ack |
| `POST` | `/api/v1/sessions/{session_id}/voice/transcript` | `{ "transcript", "is_final"?, "auto_start"? }` | `{ "transcript", "is_final", "task_id"?, "task"? }` |

When `is_final` is true, the backend creates a task from the transcript. If `auto_start` is true, it also runs `/start` and emits guides over WS.

**`TaskState`:** `{ "task_id", "session_id", "goal", "scenario_id", "status", "current_step_id"?, "steps", "screen"?, "updated_at" }`

**`status` (task):** `created` | `running` | `waiting_for_user` | `verifying` | `completed` | `failed` | `cancelled`

**`TaskStep`:** `{ "id", "index", "title", "description", "status", "guidance"? }`

**`status` (step):** `pending` | `active` | `waiting_for_user` | `verifying` | `completed` | `skipped`

**`UserActionEvent`:** `{ "type": "click"|"type"|"key"|"scroll"|"custom", "step_id"?, "payload": object, "occurred_at": ISO datetime }`

**`VerificationRequest`:** `{ "step_id", "context": object }`

**`VerificationResult`:** `{ "step_id", "status": "passed"|"failed"|"inconclusive", "message", "expected_action"?, "observed_action"?, "details": object }`

**Target bounds** use OS virtual-desktop pixels. See [`docs/COORDINATES.md`](docs/COORDINATES.md). Guides include `coordinate_space` (MVP: `virtual_screen_primary`).

**`GuidanceInstruction`** (in `steps[].guidance` and WS `guide` payload):

```json
{
  "step_id": "step-1",
  "instruction": "Click the search box",
  "target": { "x": 420, "y": 310, "width": 180, "height": 45 },
  "target_description": "Google search input",
  "action": "click",
  "wait_for": "user_action",
  "coordinate_space": "virtual_screen_primary"
}
```

**`target` bounds (`TargetBounds`):** `{ "x", "y", "width", "height" }` on `GuidanceInstruction` and in WS `guide` payloads. Full coordinate contract: [`docs/COORDINATES.md`](docs/COORDINATES.md).

On failed verification, the server may emit another `guide` with `payload.retry: true` and `verification_message`.

### Screen coordinates (MVP assumption)

This section documents how **`target.x`**, **`target.y`**, **`target.width`**, and **`target.height`** are interpreted today. It is the **current MVP assumption**, not a permanent contract. Multi-monitor and non-100% scaling may require revisiting this later (for example by adding an explicit `coordinate_space` or `monitor_id` field).

**Coordinate system:** Values are in **OS virtual-desktop / screen-space** coordinates — **physical pixel** positions on the actual display(s). They are **not** relative to a captured screenshot, a cropped region, or an application window. Origin **(0, 0)** is the top-left of the **primary** monitor. Monitors placed to the left or above the primary can use **negative** `x` or `y`.

**Multi-monitor:** For the MVP, only the **primary display** is officially supported. Behavior when the target lies on a secondary monitor is **not guaranteed**.

**DPI / scaling:** For the MVP, only **100% display scaling** is officially supported on the backend side. The backend does **not** adjust coordinates for Windows display scaling (125%, 150%, etc.). Any DPI correction is the **desktop client’s** responsibility (it knows the local `scaleFactor` and overlay geometry).

**Consumer responsibility:** The desktop client must convert these virtual-desktop coordinates into its own window/CSS space (including any physical-to-logical conversion) before drawing a highlight. The backend does **not** know the overlay window’s position or the display’s scale factor.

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
| `scenario` | Task `scenario_id` (`google_search`, `irctc_train_booking`, `generic`, …) | Selects scenario verifier rules |

Do not depend on sending `events` or `goal` from the client; the server overwrites/supplies them on each verify call.

Failed verification sets the current step back to **`active`** and the task to **`waiting_for_user`** so the client can retry.

Passed verification marks the step **`completed`** and sets the task to **`running`** until the client calls **`POST /api/v1/tasks/{task_id}/advance`** (then the next `guide` is emitted, or `task_completed` if there are no more steps).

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
| `voice_recording_started` / `voice_recording_stopped` | Hotkey recording state | `{ "recording": bool }` |
| `voice_transcript_received` | Transcript accepted | `{ "transcript", "is_final" }` |
| `voice_task_created` | Task created from final transcript | `{ "goal", "task": TaskState }` |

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
| `voice_recording_started` / `voice_recording_stopped` | **omit** | `{}` |
| `voice_transcript` | **omit** | `{ "transcript", "is_final"?, "auto_start"? }` |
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

Desktop client implementation: [`../frontend/`](../frontend/) (`frontend/README.md`). Configure `VITE_SWIFY_API_URL` if the backend is not on `http://127.0.0.1:8000`.

1. `POST /api/v1/sessions` → keep `session_id`
2. Open WebSocket `/ws/{session_id}`
3. Create a task: `POST /api/v1/tasks` **or** voice `POST .../voice/transcript` with `is_final: true` (optional `auto_start: true`)
4. `POST /api/v1/tasks/{id}/start` if not auto-started → listen for `task_started`, `guide`, `waiting_for_user`
5. `POST /api/v1/tasks/{id}/screen` with capture metadata (and use `frame_ref` for future vision backends)
6. Render `guide` (`target`, `target_description`, `coordinate_space`, `instruction`)
7. Send `user_action` (WS or `POST .../events`)
8. `POST .../verify` or WS `verification_request` — failed verify does **not** advance; listen for re-`guide` with `retry`
9. `POST .../advance` after verification passes
10. Handle `task_completed`

Optional voice flow: hotkey → `POST .../voice/recording` or WS `voice_recording_*` → STT on desktop → `voice/transcript` or WS `voice_transcript`.

## AI layer

Routing: `app/ai/router.py` → `bundle_for_goal(goal)` → `resolve_scenario(goal)` in `app/ai/scenarios/registry.py`.

| `scenario_id` | When | Package |
|---------------|------|---------|
| `google_search` | Goal mentions Google + search | `app/ai/deterministic/google_search.py` |
| `irctc_train_booking` | Goal mentions IRCTC / train booking | `app/ai/scenarios/irctc.py` (text-only MVP) |
| `generic` | Default | `app/ai/scenarios/generic.py` |

Protocols: `app/ai/protocols.py`. Grounding: `app/ai/grounding.py` (`PassthroughGrounding`). Add a scenario by registering a `TutoringScenario` in `registry.py` without changing HTTP/WS routes.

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

Ownership: **backend workstream**. Do not put product logic in `orchestrator/` or `frontend/`.
