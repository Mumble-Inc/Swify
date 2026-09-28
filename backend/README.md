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

Limits live in the process (`SWIFY_RATE_*`, `SWIFY_LESSONS_PER_IP_PER_DAY`, `SWIFY_MAX_HTTP_BODY_BYTES`, `SWIFY_MAX_MODEL_OUTPUT_TOKENS`). A spent budget returns `429` with `Retry-After: 60`. A body over the cap returns `413`. There are no accounts, so the counters are per client address and reset on restart. `SWIFY_TRUST_PROXY` stays false unless a proxy you trust sets `X-Forwarded-For`.
