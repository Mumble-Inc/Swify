# Swify

Swify is an AI visual tutor for your desktop. You describe what you want to accomplish; Swify observes the screen, understands the interface, and guides you step-by-step with on-screen highlights—not by taking over your machine.

## Purpose

Swify teaches you how to complete tasks in real applications. It follows a loop of observation, understanding, visual guidance, your action, verification, and the next step until the goal is reached.

## MVP

The first milestone is a **desktop proof of concept**. The target demo:

> “Show me how to search Google.”

In the full vision, Swify will locate the search box, highlight it, wait for you to type and submit, verify the result, and continue. **Current phase:** repository and architecture setup only—no AI, capture, or overlay yet.

## Planned architecture

| Layer | Stack |
|-------|--------|
| Desktop app | Tauri + React + TypeScript |
| Backend | Python + FastAPI |
| AI | Local models initially (zero-cost prototype) |
| Real-time | WebSocket |
| Guidance | Transparent desktop overlay |

## Repository layout

```
frontend/       # Tauri + React desktop client
backend/        # FastAPI services
shared/         # Cross-cutting types and contracts
orchestrator/   # AI build orchestrator (dev tooling; not product runtime)
docs/           # Status, architecture, decisions
```

## Documentation

- [STATUS.md](docs/STATUS.md) — current phase and next steps
- [ARCHITECTURE.md](docs/ARCHITECTURE.md) — system design
- [DECISIONS.md](docs/DECISIONS.md) — recorded architectural choices
- [AGENTS.md](AGENTS.md) — rules for humans and AI contributors

## Contributing

Keep AI logic separate from overlay/rendering, isolate platform-specific code, avoid unnecessary dependencies, and never commit secrets. Update docs when architecture changes.
