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

For now, DO NOT implement the AI, screen capture, overlay,
or major application functionality.

Only create the project structure and documentation.
