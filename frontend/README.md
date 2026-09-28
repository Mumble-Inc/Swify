# Swify frontend

Tauri 2 + React desktop shell. Overlay, command bar, Accessibility, capture, permissions.

Product docs, run/build, and environment: **[../README.md](../README.md)**. Architecture: [../docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md).

```
frontend/
  src/           # React: windows/, platform/, components/, api/
  src-tauri/     # Rust: accessibility, capture, permissions, windows, backend spawn
  scripts/       # bundle-backend.sh vendors FastAPI into the .app
```

Do not put planning, grounding, or step advancement here. Consume structured events from the backend.
