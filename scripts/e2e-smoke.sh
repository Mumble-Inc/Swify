#!/bin/sh
# End-to-end smoke: backend pytest + live FastAPI lesson start (no GUI).
# Usage (from repo root):
#   ./scripts/e2e-smoke.sh
#   ./scripts/e2e-smoke.sh --all   # also frontend npm test + cargo test
set -eu

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BACKEND="$ROOT/backend"
PORT="${SWIFY_SMOKE_PORT:-18767}"
RUN_ALL=false

for arg in "$@"; do
  case "$arg" in
    --all) RUN_ALL=true ;;
    -h|--help)
      echo "Usage: $0 [--all]"
      echo "  default: backend pytest + live HTTP IRCTC lesson smoke"
      echo "  --all:   also npm test (frontend) and cargo test (src-tauri)"
      echo "Env: SWIFY_SMOKE_PORT (default 18767)"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

PYTHON="$BACKEND/.venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  echo "e2e-smoke: missing $PYTHON — run: cd backend && uv sync" >&2
  exit 1
fi

echo "==> backend pytest"
(cd "$BACKEND" && "$PYTHON" -m pytest -q)

if [ "$RUN_ALL" = true ]; then
  echo "==> frontend npm test"
  (cd "$ROOT/frontend" && npm test)
  echo "==> cargo test"
  (cd "$ROOT/frontend/src-tauri" && cargo test -q)
fi

if lsof -ti "tcp:$PORT" >/dev/null 2>&1; then
  echo "e2e-smoke: port $PORT is in use (set SWIFY_SMOKE_PORT)" >&2
  exit 1
fi

echo "==> live HTTP smoke (127.0.0.1:$PORT)"
UVICORN_PID=""
cleanup() {
  if [ -n "$UVICORN_PID" ]; then
    kill "$UVICORN_PID" 2>/dev/null || true
    wait "$UVICORN_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

(cd "$BACKEND" && "$PYTHON" -m uvicorn app.main:app \
  --host 127.0.0.1 --port "$PORT" --log-level warning) &
UVICORN_PID=$!

ready=false
i=0
while [ "$i" -lt 40 ]; do
  if curl -sf "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then
    ready=true
    break
  fi
  i=$((i + 1))
  sleep 0.15
done
if [ "$ready" != true ]; then
  echo "e2e-smoke: backend did not become ready on port $PORT" >&2
  exit 1
fi

BASE="http://127.0.0.1:$PORT"
curl -sf "$BASE/health" | "$PYTHON" -c "import json,sys; b=json.load(sys.stdin); assert b.get('status')=='ok', b"

SESSION="$(
  curl -sf -X POST "$BASE/api/v1/sessions" | "$PYTHON" -c "import json,sys; print(json.load(sys.stdin)['id'])"
)"

OBS_JSON="$(
  cd "$BACKEND" && "$PYTHON" <<'PY'
import json
from tests.conftest import DISPLAY, element, safari_snapshot

extra = [
    element("AXTextField", "From", 200, 300, 180, 28, depth=8, in_web_area=True),
    element("AXTextField", "To", 400, 300, 180, 28, depth=8, in_web_area=True),
]
obs = safari_snapshot(url="https://www.irctc.co.in/", window_title="IRCTC", extra=extra)
print(
    json.dumps(
        {
            "observation_id": "e2e-smoke-1",
            "ax": obs.model_dump(mode="json"),
            "display": DISPLAY.model_dump(mode="json"),
        }
    )
)
PY
)"

GOAL="Book a train from Chennai to Bangalore on IRCTC"
LESSON="$(
  curl -sf -X POST "$BASE/api/v1/lessons" \
    -H "Content-Type: application/json" \
    -d "$(GOAL="$GOAL" OBS_JSON="$OBS_JSON" SESSION="$SESSION" "$PYTHON" <<'PY'
import json, os
print(json.dumps({
    "session_id": os.environ["SESSION"],
    "goal": os.environ["GOAL"],
    "observation": json.loads(os.environ["OBS_JSON"]),
}))
PY
)"
)"

LESSON_JSON="$LESSON" "$PYTHON" <<'PY'
import json, os

body = json.loads(os.environ["LESSON_JSON"])
reject = "which isn't where I'd do that"
failure = body.get("failure") or ""
assert body.get("phase") != "failed", failure
assert reject not in failure
step = body.get("current_step_id")
assert step in {
    "focus-origin",
    "enter-origin",
    "reach-booking-site-focus-address",
}, step
print(f"live smoke OK: phase={body['phase']} step={step} intent={body.get('intent')}")
PY

echo "e2e-smoke: all checks passed"
