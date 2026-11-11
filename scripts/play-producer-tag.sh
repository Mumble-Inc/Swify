#!/bin/sh
# Producer tag on push. Non-blocking; failures never block git.
set +e

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
AUDIO_DIR="${SWIFY_AUDIO_DIR:-$ROOT/assets/audio}"
TAG_M4A="$AUDIO_DIR/sai-producer-tag.m4a"
TAG_MP3="$AUDIO_DIR/sai-producer-tag.mp3"
TAG_WAV="$AUDIO_DIR/sai-producer-tag.wav"

play_bg() {
  # shellcheck disable=SC2091
  ( "$@" >/dev/null 2>&1 ) &
}

if [ -f "$TAG_M4A" ]; then
  play_bg afplay "$TAG_M4A"
elif [ -f "$TAG_MP3" ]; then
  play_bg afplay "$TAG_MP3"
elif [ -f "$TAG_WAV" ]; then
  play_bg afplay "$TAG_WAV"
else
  # Drop a file at assets/audio/sai-producer-tag.m4a for a real tag.
  play_bg say -v Samantha "Sai got that dope"
fi

exit 0
