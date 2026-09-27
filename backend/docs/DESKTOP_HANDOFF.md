# Swify desktop client handoff

**Audience:** Josh (Tauri + React desktop) and desktop-focused Cursor agents.  
**Backend base URL (local):** `http://127.0.0.1:8000`  
**Authoritative code:** `backend/app/schemas/`, `backend/app/services/task_service.py`, `backend/app/ws/routes.py`

---

## 1. Swify overview

Swify is an **AI visual tutor** for the desktop. The user states a goal in natural language (for example, “Teach me how to search Google”). Swify observes what is on screen, decides what the user should do next, draws **guidance** (highlights, instructions), waits for the **user** to perform the action, **verifies** the outcome, then moves to the next step until the task is complete.

**Core loop:**

```
OBSERVE → UNDERSTAND → GUIDE → USER ACTION → VERIFY → NEXT STEP
```

Swify **teaches** the user. It does **not** autonomously click, type, or control the computer on the user’s behalf. The desktop captures input and screen data; the backend owns tutoring semantics, verification, and progression.

---

## 2. Current architecture

| Layer | Technology | Role |
|--------|------------|------|
| Desktop (Josh) | Tauri + React + TypeScript (`apps/desktop/`) | Screen capture, overlay, input capture, voice hotkey + local STT |
| Backend | Python FastAPI (`backend/`) | Sessions, tasks, scenario routing, guidance, verification, WebSocket events |
| Persistence | SQLite (`SWIFY_DATABASE_URL`, default `sqlite:///./swify.db`) | Sessions, tasks, persisted user events |
| Realtime | WebSocket `ws://{host}/ws/{session_id}` | Guides, verification, voice acks, task lifecycle |
| AI / scenarios | `app/ai/scenarios/registry.py` + protocols in `app/ai/protocols.py` | Pluggable screen understanding, grounding, planning, guidance, verification per scenario |

### Tutoring engine flow (backend)

1. **Create task** with a `goal` → `scenario_id` is set from goal (`bundle_for_goal`).
2. **Start task** → planner returns `steps`; first step is **activated**.
3. On activate: **screen understanding** (`analyze_frame` with `frame_ref` from `TaskState.screen`), **target grounding**, **guidance generation** → persisted on step + broadcast on WebSocket.
4. Task enters **`waiting_for_user`**.
5. Desktop sends **user actions** (REST or WS) → events stored; task may return to `running` briefly on ingest.
6. Desktop calls **verify** → verifier runs with server-enriched context → `passed` / `failed` / `inconclusive`.
7. On **pass**: step `completed`, task `running`; desktop must call **advance**.
8. On **fail**: step stays **active**, task **`waiting_for_user`**, server emits a new **`guide`** with `retry: true` and `verification_message`.
9. **Advance** → next step (repeat from 3) or **`task_completed`** if no more steps.

### Scenario registry (current)

Resolved in order; first non-generic match wins (`resolve_scenario` in `registry.py`):

| `scenario_id` | Match rule (goal string) | Notes |
|---------------|--------------------------|--------|
| `google_search` | contains `"google"` and `"search"` (case-insensitive) | Deterministic bounds + event-based verification |
| `irctc_train_booking` | contains `"irctc"`, or both `"train"` and `"book"` | Scaffold: text guidance, **no** overlay bounds |
| `generic` | fallback | Single step, `target: null`, `action: wait` |

---

## 3. Responsibility split

### Backend owns

- Session and task CRUD and **task state machine**
- **Scenario resolution** and per-scenario planner / screen / grounding / guidance / verifier
- **Verification** and **retry / re-guide** behavior
- Merging **verification context** (`events`, `goal`, `scenario`) server-side
- **WebSocket event semantics** and payloads
- Persisting user action events for verification

### Desktop owns

- **Screen capture** and supplying `ScreenCaptureMeta` via `POST .../screen`
- **Transparent overlay** rendering (highlights, arrows, copy, focus hints)
- Mapping pointer/keyboard activity to **`user_action`** / REST `events`
- **Microphone, hotkey, local STT** (backend only receives recording state + transcript)
- Calling **verify** and **advance** at the right times
- **Rendering** whatever the backend sends in `guide` (do not invent steps or targets)

### Desktop should **not**

- Implement its own tutoring planner, verifier, or scenario routing
- Auto-advance on verify pass (backend requires explicit **`POST .../advance`**)
- Treat verify **FAIL** as task completion
- Hardcode Google-specific step IDs or bounds (use `guide` + `scenario_id` from backend)
- Duplicate backend REST routes inside the desktop app
- Send fake `events` / `goal` in verify context expecting them to override server merge (server supplies authoritative `events` and `scenario`)
- Perform autonomous clicks or typing “for” the user

---

## 4. REST API contract

All JSON bodies/responses unless noted. Errors: **400** / **404** with `{ "detail": "..." }`.

### Health

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/health` | Liveness (`HealthResponse`: `status`, `service`, `version`) |

### Sessions

| Method | Path | When to call |
|--------|------|----------------|
| `POST` | `/api/v1/sessions` | Once per desktop tutoring session (or app launch) |
| `GET` | `/api/v1/sessions/{session_id}` | Rehydrate session metadata |
| `DELETE` | `/api/v1/sessions/{session_id}` | End session (**204**, no body) |

**`POST /api/v1/sessions`**

Request (`CreateSessionRequest`):

```json
{ "metadata": {} }
```

Response **201** (`Session`):

```json
{
  "id": "session-…",
  "created_at": "2026-01-01T12:00:00+00:00",
  "metadata": {}
}
```

Store `id` for tasks, WebSocket URL, and voice routes.

### Tasks

| Method | Path | When to call |
|--------|------|----------------|
| `POST` | `/api/v1/tasks` | User goal is known (typed or from voice transcript) |
| `GET` | `/api/v1/tasks/{task_id}` | Poll state after reconnect or if WS missed |
| `POST` | `/api/v1/tasks/{task_id}/start` | After create (unless voice used `auto_start: true`) |
| `POST` | `/api/v1/tasks/{task_id}/screen` | After capture; before or during steps so `frame_ref` + display meta are set |
| `POST` | `/api/v1/tasks/{task_id}/events` | User did something relevant to the current step |
| `POST` | `/api/v1/tasks/{task_id}/verify` | User believes they completed the guided action |
| `POST` | `/api/v1/tasks/{task_id}/advance` | **Only after** verify returned `status: "passed"` for current step |

**`POST /api/v1/tasks`**

Request (`CreateTaskRequest`):

```json
{
  "session_id": "session-…",
  "goal": "Teach me how to search Google"
}
```

- `goal`: 1–2000 characters.

Response **201** (`TaskState`): `task_id`, `session_id`, `goal`, `status` (`created`), `scenario_id`, `steps` (empty until start), `screen` (optional), `current_step_id`, `updated_at`.

**`POST /api/v1/tasks/{task_id}/start`**

No body. Response: full `TaskState` with `steps` populated, first step `active`, `status`: `waiting_for_user`, `current_step_id` set, first step’s `guidance` filled.

Also emits WebSocket: `task_started`, `guide`, `waiting_for_user` (see §5).

**`POST /api/v1/tasks/{task_id}/screen`**

Request (`ScreenObservationRequest`):

```json
{
  "screen": {
    "frame_ref": "capture-uuid-or-path",
    "display_width": 1920,
    "display_height": 1080,
    "scale_factor": 1.0,
    "coordinate_space": "virtual_screen_primary"
  }
}
```

Response: updated `TaskState` with `screen` set. **Does not** by itself emit a new `guide` or re-run overlay logic; it stores metadata used on the next guide/verify `analyze_frame` call. The backend does **not** load or decode image bytes from `frame_ref` today.

**`POST /api/v1/tasks/{task_id}/events`**

Request (`IngestEventRequest`):

```json
{
  "event": {
    "type": "click",
    "step_id": "step-1",
    "payload": { "x": 450, "y": 320 },
    "occurred_at": "2026-01-01T12:01:00+00:00"
  }
}
```

`type`: `click` | `type` | `key` | `scroll` | `custom`.  
Response: `TaskState`. Events are **append-only** in storage for verification.

**`POST /api/v1/tasks/{task_id}/verify`**

Request (`VerifyTaskRequest`):

```json
{
  "verification": {
    "step_id": "step-1",
    "context": {}
  }
}
```

Optional client `context` keys (scenario-specific, e.g. Google tests): `search_box_focused`, `search_submitted`, `simulate_failure`. Server always adds `events`, `goal`, `scenario`.

Response (`VerificationResult`):

```json
{
  "step_id": "step-1",
  "status": "passed",
  "message": "Search box interaction detected.",
  "expected_action": "click or type in search box",
  "observed_action": "click",
  "details": { "scenario": "google_search", "event_count": 1 }
}
```

`status`: `passed` | `failed` | `inconclusive`.

**`POST /api/v1/tasks/{task_id}/advance`**

No body. Fails with **400** if current step is not `completed`. On success: activates next step (WS `next_step`, `task_started`, `guide`, `waiting_for_user`) or completes task (`task_completed`).

### Voice (session-scoped)

| Method | Path | When to call |
|--------|------|----------------|
| `POST` | `/api/v1/sessions/{session_id}/voice/recording` | Hotkey down/up |
| `POST` | `/api/v1/sessions/{session_id}/voice/transcript` | Final (or interim) STT result |

**Recording**

```json
{ "recording": true }
```

Response: `{ "recording": true }`. Broadcasts WS `voice_recording_started` or `voice_recording_stopped`.

**Transcript**

```json
{
  "transcript": "Teach me how to search Google",
  "is_final": true,
  "auto_start": true
}
```

- `is_final: false` → ack only, no task (`task: null` in response).
- `is_final: true` → creates task; if `auto_start: true`, runs start and emits tutoring WS events.

Response (final):

```json
{
  "transcript": "Teach me how to search Google",
  "is_final": true,
  "task_id": "task-…",
  "task": { /* TaskState JSON */ }
}
```

---

## 5. WebSocket contract

**Connect:** `ws://127.0.0.1:8000/ws/{session_id}`  
Session must exist (`POST /api/v1/sessions`). Unknown session → close **4404**.

### Server envelope (`WsEnvelope`)

Every server message is JSON:

```json
{
  "type": "guide",
  "session_id": "session-…",
  "task_id": "task-…",
  "payload": {},
  "timestamp": "2026-01-01T12:00:00+00:00"
}
```

`session_id` / `task_id` may be `null` when not applicable.

### Client → server format

Not wrapped in the server envelope. Send:

```json
{
  "type": "user_action",
  "task_id": "task-…",
  "payload": { "step_id": "step-1", "action_type": "click" }
}
```

#### Messages that do **not** require `task_id`

| `type` | `payload` | Backend behavior |
|--------|-----------|------------------|
| `screen_ready` | optional | Broadcasts `screen_ready` `{ "ready": true }` |
| `overlay_ready` | optional | Broadcasts `overlay_ready` `{ "ready": true }` |
| `voice_recording_started` | `{}` | Same as REST recording `true` |
| `voice_recording_stopped` | `{}` | Same as REST recording `false` |
| `voice_transcript` | `{ "transcript", "is_final"?, "auto_start"? }` | Same as REST transcript |

#### Messages that **require** `task_id`

| `type` | `payload` | Backend behavior |
|--------|-----------|------------------|
| `user_action` | `step_id?`, `action_type` (default `click`), plus arbitrary fields | Ingests `UserActionEvent` |
| `action_completed` | same as `user_action` | Same ingest path |
| `verification_request` | `{ "step_id", "context"? }` | Runs `verify_task` |

Missing `task_id` on task-scoped types → `error` `{ "message": "task_id required" }`.

### Server → client events (implemented)

| `type` | Purpose | Important `payload` |
|--------|---------|---------------------|
| `session_started` | Connection accepted | `{}` |
| `task_started` | Step activated (incl. first on start/advance) | Full **`TaskState`** (all fields in `payload`) |
| `guide` | Overlay instruction | `GuidanceInstruction` fields; on retry also `retry: true`, `verification_message` |
| `waiting_for_user` | Backend waiting | `{ "step_id" }` on activate; or `{ "received": true, "event_type": "click" }` after ingest |
| `verification_started` | Verify begun | `{ "step_id" }` |
| `verification_result` | Verify finished | `VerificationResult` fields at top level of `payload` |
| `step_completed` | Step passed verify | `{ "step_id" }` |
| `next_step` | About to activate next step | `{ "step_id" }` (upcoming step id) |
| `task_completed` | No more steps | Full **`TaskState`** in `payload` |
| `screen_ready` | Ack client `screen_ready` | `{ "ready": true }` |
| `overlay_ready` | Ack client `overlay_ready` | `{ "ready": true }` |
| `error` | Bad message | `{ "message": "..." }` |
| `voice_recording_started` / `voice_recording_stopped` | Recording state | `{ "recording": bool }` |
| `voice_transcript_received` | Transcript stored | `{ "transcript", "is_final" }` |
| `voice_task_created` | Task from final transcript | `{ "goal", "task": TaskState }`; envelope `task_id` set |

There is **no** `task_state` event type; use `task_started`, `task_completed`, or `GET /api/v1/tasks/{task_id}`.

---

## 6. Guidance / overlay contract

### `GuidanceInstruction` (REST `steps[].guidance` and WS `guide` payload)

Defined in `app/schemas/common.py`:

| Field | Type | Meaning |
|-------|------|---------|
| `type` | string | Default `"guide"` (literal on model) |
| `step_id` | string | Active step |
| `instruction` | string | Human-readable text for UI |
| `target` | `{ x, y, width, height }` or `null` | Highlight rectangle; **null** for generic/IRCTC scaffold steps |
| `target_description` | string or `null` | Accessible / fallback label when bounds missing |
| `action` | `click` \| `type` \| `scroll` \| `hover` \| `focus` \| `wait` | Intended user action semantics |
| `wait_for` | string | Default `"user_action"` |
| `coordinate_space` | string | MVP: `"virtual_screen_primary"` |

**WS-only fields** (only on `type: "guide"` after failed verify):

| Field | Meaning |
|-------|---------|
| `retry` | `true` — replace overlay with this guide; do not advance |
| `verification_message` | Verifier `message` explaining failure |

`expected_action` / `observed_action` appear on **`verification_result`**, not on the guide.

### How to interpret `guide`

1. Read `instruction` + `target_description` for copy.
2. If `target` is non-null, draw highlight at `target` in `coordinate_space` (see §7).
3. Use `action` for cursor/icon affordance (click vs type vs wait).
4. Wait for user input; send events; call verify when appropriate.
5. On `retry: true`, update overlay and show `verification_message`; do not call `advance`.

---

## 7. Coordinates

Source of truth: [`COORDINATES.md`](./COORDINATES.md).

- **`coordinate_space`:** `"virtual_screen_primary"` (MVP).
- **Origin:** top-left of the **primary display** in the OS **virtual desktop** coordinate system.
- **Units:** logical pixels at **100% scaling** on that display.
- **`target`:** axis-aligned rectangle `{ x, y, width, height }`.

**MVP assumptions:** single primary monitor, 100% scale. The backend does **not** convert Retina/DPI or secondary monitors.

**Desktop responsibilities:**

1. Send accurate `display_width`, `display_height`, `scale_factor` on `POST .../screen`.
2. Map captured frames and pointer events into `virtual_screen_primary` before interpreting `guide.target` or sending click coordinates in event payloads.

**Not supported yet:** multi-monitor layout, per-monitor spaces, backend-side DPI transforms. Do not invent conversion formulas in the backend contract; implement client-side mapping only as needed to match the documented space.

---

## 8. Screen capture

**Endpoint:** `POST /api/v1/tasks/{task_id}/screen` (see §4).

| Field | Role |
|-------|------|
| `frame_ref` | Opaque client-defined reference (path, id, hash). Passed into `analyze_frame` as `image_ref`. |
| `display_width` / `display_height` | Optional; forwarded in analysis context |
| `scale_factor` | Default `1.0` |
| `coordinate_space` | Default `virtual_screen_primary` |

**What the backend does today:** persists `TaskState.screen` and passes `frame_ref` + display metadata into scenario `ScreenUnderstanding.analyze_frame`.  

**What it does not do:** decode screenshots, run OCR, or vision models on arbitrary pixels. Google Search uses **deterministic** element bounds keyed off `step_id` in context, not real image analysis. Generic/IRCTC scenarios return empty `elements` with stub messages.

**Desktop:** still capture and send screen metadata so future vision backends can use the same contract.

---

## 9. Voice flow

Backend does **not** access the microphone. Desktop implements hotkey + STT.

```
HOTKEY (desktop)
  → POST .../voice/recording { "recording": true }
     or WS { "type": "voice_recording_started", "payload": {} }
  → local STT
  → POST .../voice/transcript { "transcript", "is_final": true, "auto_start": true }
     or WS { "type": "voice_transcript", "payload": { ... } }
  → backend: voice_transcript_received
  → if is_final: create task (+ optional start)
  → voice_task_created + tutoring events if auto_start
```

Interim partial transcripts: `is_final: false` → no task; useful for UI only.

Session voice state is also stored under `session.metadata.voice` (`recording`, `last_transcript`, `updated_at`).

---

## 10. Google Search current flow

**Goal example:** `"Show me how to search Google"` or `"Teach me how to search Google"`  
**`scenario_id`:** `google_search`  
**Steps:** `step-1`, `step-2` (fixed ids from deterministic planner)

This is **not** real vision. Bounds are constants / step-based stubs (`SEARCH_BOX_BOUNDS`, `SEARCH_BUTTON_BOUNDS`); verification uses **persisted user events** (+ optional context flags).

| Phase | Behavior |
|-------|----------|
| Create + start | Two steps planned; step-1 guide: *"Click the Google search box"*, `target` ≈ `{ x: 420, y: 310, width: 180, height: 45 }` |
| Step 1 | User `click` or `type` on step-1 → verify → **pass** if click/type event for step-1 (or `context.search_box_focused: true`) |
| Advance | Step-2 guide: *"Press Enter or click Google Search…"* |
| Step 2 | User `key` with `Enter`/`Return`, or `payload.action: "submit_search"`, or `context.search_submitted: true` → verify → **pass** |
| Advance | `task_completed`, `current_step_id: null` |

Step 2 **fails** if only a click is recorded without submit semantics (see `test_google_search_verify_step2_fails_on_click_only`).

---

## 11. Failure / re-guide behavior

On verify **`failed`** or **`inconclusive`** (treated like fail for progression):

- Step returns to **`active`** (not `completed`).
- Task → **`waiting_for_user`**.
- Server emits **`guide`** with same structure plus **`retry: true`** and **`verification_message`**.
- **`advance`** remains invalid until a later **passed** verify marks step `completed`.

Desktop must:

- Show the new guide and message.
- **Not** call `advance`.
- **Not** show task completion UI.

On **`passed`**:

- Step → `completed`, task → `running`.
- WS: `verification_result`, `step_completed`.
- Desktop **must** call **`POST .../advance`** to continue.

---

## 12. Desktop implementation checklist

- [ ] `POST /api/v1/sessions` — persist `session_id`
- [ ] WebSocket connect `/ws/{session_id}`; handle `session_started`
- [ ] Reconnect strategy: re-subscribe; `GET` task state if needed
- [ ] `POST /api/v1/tasks` or voice transcript with `is_final`
- [ ] `POST /api/v1/tasks/{id}/start` (unless `auto_start`)
- [ ] Screen capture + `POST .../screen` with `frame_ref` and display meta
- [ ] Listen for `task_started`, `guide`, `waiting_for_user`
- [ ] Overlay: `instruction`, `target`, `target_description`, `action`
- [ ] Map coordinates per `coordinate_space` (§7)
- [ ] Capture clicks/keys; `user_action` or `POST .../events` with correct `step_id`
- [ ] `POST .../verify` or `verification_request` when user finishes step
- [ ] On `verification_result.status === "passed"` → `advance` only then
- [ ] On fail → render re-guide (`retry`, `verification_message`)
- [ ] `task_completed` UI
- [ ] Voice: recording REST/WS + transcript → task
- [ ] Handle `error` payloads; HTTP 4xx from REST
- [ ] Optional: `screen_ready` / `overlay_ready` handshakes

---

## 13. Current limitations

- No real vision, OCR, or DOM understanding on screenshots
- Google bounds are **deterministic**, not detected from pixels
- IRCTC: planner + text only; **no** real booking flow or targets
- Generic scenario: single wait step, stub verifier (needs events to pass)
- No multi-monitor / DPI coordinate transforms in backend
- No OS hotkey or microphone in backend
- No autonomous computer input from backend
- No mobile client
- `orchestrator/` is dev tooling — **not** part of product runtime; desktop should not depend on it

---

## 14. Integration rules

1. **Backend is source of truth** for task status, steps, and tutoring semantics.
2. **Render backend guidance**; do not invent steps, targets, or verify outcomes on the client.
3. **Do not duplicate** backend endpoints inside the desktop except as HTTP/WS client calls.
4. **Stay scenario-agnostic** on the desktop (`scenario_id` is informational; UI follows `guide`).
5. **Do not change** backend contracts unless blocked; document the gap first.
6. **Do not modify** `orchestrator/` for desktop integration work.

---

## 15. Example end-to-end session (Google Search)

```http
POST /api/v1/sessions
{ "metadata": {} }
→ 201 { "id": "session-abc", ... }
```

```http
WS connect ws://127.0.0.1:8000/ws/session-abc
← { "type": "session_started", "session_id": "session-abc", "payload": {} }
```

```http
POST /api/v1/tasks
{ "session_id": "session-abc", "goal": "Show me how to search Google" }
→ 201 { "task_id": "task-xyz", "scenario_id": "google_search", "status": "created", "steps": [] }
```

```http
POST /api/v1/tasks/task-xyz/screen
{
  "screen": {
    "frame_ref": "frame-001",
    "display_width": 1920,
    "display_height": 1080,
    "scale_factor": 1.0,
    "coordinate_space": "virtual_screen_primary"
  }
}
```

```http
POST /api/v1/tasks/task-xyz/start
→ 200 TaskState: status waiting_for_user, current_step_id step-1, steps[0].guidance with target
```

```text
← WS task_started (payload = full TaskState)
← WS guide { step_id, instruction, target, action, coordinate_space, ... }
← WS waiting_for_user { step_id: "step-1" }
```

```http
POST /api/v1/tasks/task-xyz/events
{ "event": { "type": "click", "step_id": "step-1", "payload": { "x": 450, "y": 320 } } }
```

```http
POST /api/v1/tasks/task-xyz/verify
{ "verification": { "step_id": "step-1", "context": {} } }
→ { "status": "passed", "message": "Search box interaction detected.", ... }
```

```text
← WS verification_started / verification_result / step_completed
```

```http
POST /api/v1/tasks/task-xyz/advance
→ current_step_id step-2, new guide on step 2
```

Repeat events + verify for `step-2` (e.g. `key` + `Enter`), `advance` again:

```http
→ final TaskState status completed, current_step_id null
← WS task_completed
```

---

## Backend status at handoff

- **Branch context:** tutoring MVP contracts in `backend/` as described above.
- **Tests:** run `cd backend && pytest` — **32 tests** passing at handoff (verify locally after pulling).

For OpenAPI detail: `http://127.0.0.1:8000/docs` when the server is running.
