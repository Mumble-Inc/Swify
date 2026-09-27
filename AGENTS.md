# Swify

Swify is an AI visual tutor.

The user tells Swify what they want to do.
Swify observes the screen, identifies the relevant UI element,
draws visual guidance over the screen, waits for the user,
verifies the result, and continues step-by-step.

## Core loop

OBSERVE → UNDERSTAND → GUIDE → USER ACTION → VERIFY → NEXT STEP

## Planned architecture

- Desktop app: Tauri + React + TypeScript
- Backend: Python + FastAPI
- AI: local models initially
- Communication: WebSocket
- Overlay: transparent desktop overlay

## Rules

- Swify teaches the user rather than automatically doing everything for them.
- Keep AI logic separate from overlay/rendering logic.
- Keep platform-specific code isolated.
- Do not add unnecessary dependencies.
- Do not rewrite unrelated code.
- Never commit API keys or secrets.
- Update documentation when architecture changes.
- Keep the code modular so two developers can work independently.

## Current MVP

Build a desktop proof of concept first.

First demo:
"Show me how to search Google."

The AI should eventually identify the search box,
visually highlight it, wait for the user, detect the action,
verify the result, and continue.

## Frontend / desktop

Own `apps/desktop/` (Tauri + React + TypeScript): the desktop interface and visual guidance layer.

- Transparent / overlay window, positioning, and user interaction
- Overlay rendering: circles, arrows, highlights, spotlights, animated cursor/finger, instruction text
- Receive structured instructions from the backend
- Send user-action events and status back to the backend

Do not build the AI. Consume the backend's structured instructions through the agreed interface. Extend the existing Tauri/React scaffold; do not replace it unnecessarily.

Do not modify `orchestrator/`, backend code, shared contracts (unless coordinated), `.git/`, generated directories (`dist/`, `node_modules/`, `target/`), or architecture decisions in `docs/`.

Before architectural changes, read `AGENTS.md`, `docs/STATUS.md`, `docs/ARCHITECTURE.md`, and `docs/DECISIONS.md`.
