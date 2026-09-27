# Live screen → VLM frame transfer (local MVP)

## Decision

Desktop and Python backend run on the **same machine**. Captured PNGs are written to a **shared directory**; the backend loads them by **absolute path** in `frame_ref`. No image bytes on WebSocket or REST.

## Directory

| Component | Resolution order |
|-----------|------------------|
| **Tauri** `persist_capture_png` | `frames_dir` arg → `SWIFY_FRAMES_DIR` → `~/.swify/frames` |
| **Backend** `get_frames_directory()` | `SWIFY_frames_dir` / `SWIFY_FRAMES_DIR` / settings → `~/.swify/frames` |

Set the same path in dev if you override defaults, e.g.:

```bash
export SWIFY_FRAMES_DIR="$HOME/.swify/frames"
```

Frontend optional: `VITE_SWIFY_FRAMES_DIR` (passed into the Rust persist command).

## Flow

1. Desktop hides overlay → `capture_monitor` (primary display, xcap).
2. Desktop `persist_capture_png` → absolute path.
3. `POST /api/v1/tasks/{id}/screen` with `ScreenCaptureMeta` (`frame_ref`, dimensions, `scale_factor`).
4. `POST /api/v1/tasks/{id}/start` or `/advance` → `_build_guidance` → VLM → grounding → `guide` over WebSocket.

`refresh_guide: true` on `POST .../screen` rebuilds guidance for the **active** step without advancing (retry / re-observe).

## Contracts (unchanged shape)

- `ScreenObservationRequest`: `{ "screen": ScreenCaptureMeta, "refresh_guide": false }`
- `frame_ref`: absolute file path, `file://` URL, or filename under the frames directory

## Overlay

Capture hides the Swify overlay window before grabbing pixels so the VLM sees the desktop underneath.
