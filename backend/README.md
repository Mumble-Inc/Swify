# Swify backend

FastAPI tutoring service. Observes in, guidance out. The only task/step state machine.

Product docs, run/build, and environment: **[../README.md](../README.md)**. Architecture: [../docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md).

```
backend/
  app/
    api/           # /health, /api/v1/sessions, /api/v1/lessons
    domain/        # observation, plan, coordinates
    planning/      # browser search + model-assisted plans
    grounding/     # Accessibility then VLM
    verification/  # step-specific evidence
    services/      # lifecycle.py
    llm/           # OpenRouter client
    ws/            # /ws/{session_id}
  tests/
```

```sh
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
pytest
```
