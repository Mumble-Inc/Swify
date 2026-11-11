#!/bin/sh
# Record a real test-health snapshot and push if today's report is new or changed.
# Uses YOUR git identity so GitHub can count the contribution (verified email required).
#
# Install (macOS, once):
#   cp scripts/com.swify.daily.plist.example ~/Library/LaunchAgents/com.swify.daily.plist
#   launchctl load ~/Library/LaunchAgents/com.swify.daily.plist
#
# Manual run:
#   ./scripts/daily-contribution.sh
#   SWIFY_CONTRIBUTION_BRANCH=main ./scripts/daily-contribution.sh
set -eu

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

DATE="$(date +%Y-%m-%d)"
TIME="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
REPORT_DIR="$ROOT/reports/daily"
REPORT="$REPORT_DIR/$DATE.json"
BACKEND="$ROOT/backend"
PYTHON="${SWIFY_PYTHON:-$BACKEND/.venv/bin/python}"
BRANCH="${SWIFY_CONTRIBUTION_BRANCH:-$(git rev-parse --abbrev-ref HEAD)}"
REMOTE="${SWIFY_CONTRIBUTION_REMOTE:-origin}"

mkdir -p "$REPORT_DIR"

if [ ! -x "$PYTHON" ]; then
  echo "daily-contribution: missing $PYTHON" >&2
  exit 1
fi

# Quick health signal — not a full CI run (use e2e-smoke locally for that).
PYTEST_OUT="$(
  cd "$BACKEND" && "$PYTHON" -m pytest -q 2>&1 | tail -1
)" || PYTEST_OUT="pytest failed"

BUILD_ID="$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo unknown)"

TMP="$(mktemp)"
cat >"$TMP" <<EOF
{
  "date": "$DATE",
  "recorded_at_utc": "$TIME",
  "git_sha": "$BUILD_ID",
  "pytest_summary": $(printf '%s' "$PYTEST_OUT" | "$PYTHON" -c 'import json,sys; print(json.dumps(sys.stdin.read().strip()))'),
  "ok": $(printf '%s' "$PYTEST_OUT" | grep -q 'passed' && echo true || echo false)
}
EOF

if [ -f "$REPORT" ] && cmp -s "$TMP" "$REPORT"; then
  rm -f "$TMP"
  echo "daily-contribution: $DATE unchanged — nothing to push"
  exit 0
fi

mv "$TMP" "$REPORT"

git add "$REPORT"
if git diff --cached --quiet; then
  echo "daily-contribution: nothing staged"
  exit 0
fi

git commit -m "chore(health): daily test record $DATE"

git push "$REMOTE" "$BRANCH" || {
  echo "daily-contribution: push failed (pull/rebase may be needed)" >&2
  exit 1
}

echo "daily-contribution: pushed $DATE on $BRANCH"
