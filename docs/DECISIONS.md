# Decisions

## The backend owns task state

The desktop client reports observations and renders guidance. It has no advance endpoint, no local step counter, and no timer that decides a step is done. Duplicate WebSocket events cannot double-advance because a per-step flag is set under a per-task lock.

## Accessibility first, vision second

macOS Accessibility reports exact bounds, roles, and labels. A VLM is used only when that tree cannot answer. Verification is deterministic Accessibility evidence; it does not ask a model “did they do it?”.

## Logical-global coordinates

Targets are always macOS points with a virtual-screen origin. Screenshot pixels are converted once, in a named function, including the display origin divided by the scale factor. The renderer never divides by `devicePixelRatio`.

## No invented targets

If scoring cannot clear the bar, the overlay says so. Highlighting a toolbar, a window, or a guessed rectangle is treated as a bug.

## No demo fallback

A goal that cannot be planned fails with a message the user can act on. The product does not silently switch to a canned Google script.

## Teach, don’t operate

Swify never clicks, types, submits, or navigates. The user does.

## Limits stay in the tutoring process

There are no accounts and no database. Request budgets, the daily lesson cap, and the HTTP body cap are in-memory counters on that process. They are not a shared quota store. Screenshot reads are limited to the frames directory the desktop app writes.

## Tutoring process is part of the app

The bundled `.app` starts its own FastAPI process. The webview does not assume a developer `uvicorn` is running on port 8000.
