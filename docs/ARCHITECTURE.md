# Architecture

Swify teaches a person to use their own computer. The person performs every action. Swify observes, points, and verifies.

```
goal → plan → observe → ground → guide → wait → verify → next step
```

## Ownership

| Layer | Owns | Must not own |
|---|---|---|
| React (`frontend/src`) | Overlay, command bar, visual state | Task progression |
| Tauri/Rust (`frontend/src-tauri`) | Accessibility, capture, permissions, windows, launching the tutoring process | Teaching decisions |
| FastAPI (`backend/`) | Task/step lifecycle, planning, grounding, verification | Overlay drawing |

There is one state machine: `backend/app/services/lifecycle.py`.

Phases: `CREATED → CAPTURING → ANALYZING → GUIDING → WAITING_FOR_USER → VERIFYING → ADVANCING → COMPLETED | FAILED`.

A step advances exactly once, under a per-task lock, keyed by `task_id + step_id`. Observations carry `for_step_id`; a late reading for a previous step is discarded.

## Observation

The desktop client reports what it sees. It never claims a step is done.

- **Accessibility snapshot** — full interactive tree of the frontmost window. Primary source.
- **Focus poll** — cheap, every 300 ms while waiting, sent only on change.
- **Captured frame** — a real PNG on disk, attached only when Accessibility cannot describe the window, or when the backend asks for one.

## Grounding

`CANDIDATES → EVIDENCE → SCORING → AUTHORITATIVE WINNER`

Result is `TARGET FOUND` (tight bounds) or `TARGET NOT FOUND`. Nothing is invented for the overlay to draw.

Accessibility is tried first. A vision model is used only when that produced no confident answer and a frame exists.

## Verification

Each step has its own requirement (`target_focused`, `focus_value_present`, `window_title_contains`, …). Clicking the address bar is proved by that field taking focus — not by Google having loaded.

Pending ≠ failed. “Not done yet” keeps waiting.

## Planning

Browser search and “open this site” are deterministic from the goal plus the live window. Everything else may ask a text model, which may only name labels Accessibility actually reported. There is no demo-script fallback.

## Coordinates

Five spaces. Canonical for targets: **logical global** (points, virtual-screen origin). Transforms are named functions in `backend/app/domain/coordinates.py`. The overlay subtracts the display origin; it never divides by a scale factor.

## Desktop shell

Two windows:

- `overlay` — display-sized, click-through, always-on-top. Draws only.
- `command` — compact, focusable. ⌘⇧Space.

The bundled app starts the tutoring process itself (port `18765`). During `tauri dev` it reuses a process already bound to that port, or starts one from `backend/.venv`.
