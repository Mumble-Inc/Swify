#!/bin/sh
# Wire Swify git hooks (producer tag on push) for this repo.
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
chmod +x "$ROOT/.githooks/pre-push" "$ROOT/scripts/play-producer-tag.sh"
git -C "$ROOT" config core.hooksPath .githooks
echo "Installed .githooks for $(basename "$ROOT") — pre-push will play the producer tag."
