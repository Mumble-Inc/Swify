#!/bin/sh
# Vendor the tutoring service into the app bundle's Resources.
# Run from the frontend/ directory (npm run bundle-backend).
set -eu

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DEST="$ROOT/frontend/src-tauri/resources"
BACKEND="$ROOT/backend"

PYTHON="${SWIFY_PYTHON:-}"
if [ -z "$PYTHON" ] && [ -x "$BACKEND/.venv/bin/python" ]; then
  PYTHON="$BACKEND/.venv/bin/python"
fi
if [ -z "$PYTHON" ]; then
  PYTHON="$(command -v python3)"
fi

rm -rf "$DEST/backend" "$DEST/pydeps"
mkdir -p "$DEST/backend" "$DEST/pydeps"

cp -R "$BACKEND/app" "$DEST/backend/app"

"$PYTHON" -m pip install \
  --quiet --upgrade \
  --disable-pip-version-check \
  --target "$DEST/pydeps" \
  "fastapi>=0.115.0" \
  "uvicorn[standard]>=0.32.0" \
  "pydantic>=2.9.0" \
  "pydantic-settings>=2.6.0" \
  "pillow>=10.4.0" \
  "httpx>=0.27.0"

# Bytecode is noise in the bundle and can be rebuilt on first launch.
find "$DEST" -type d -name "__pycache__" -prune -exec rm -rf {} +
echo "bundled backend → $DEST"
