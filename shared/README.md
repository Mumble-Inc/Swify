# Shared contracts

Cross-cutting **API contracts** between the Swify desktop client and backend.

## Source of truth (MVP)

- **OpenAPI:** run the backend and open `/docs` (`backend/app/main.py`).
- **Human guide:** [`backend/README.md`](../backend/README.md) — endpoints, WebSocket types, guidance JSON, verification.

Python Pydantic models live in `backend/app/schemas/` for now. When the frontend needs generated TypeScript types, we can mirror or export schemas here without moving runtime logic.

## Boundary

| Layer | Owns |
|-------|------|
| **Backend** | Session/task state, planning, verification, guidance semantics |
| **Desktop (`apps/desktop/`)** | Overlay rendering, capture hooks, sending user actions |

The frontend must **not** parse raw LLM text; it consumes structured `guide`, `TaskState`, and `verification_result` messages only.
