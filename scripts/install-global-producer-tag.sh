#!/bin/sh
# Producer tag on every git push (all repos on this Mac).
set -eu

CONFIG="$HOME/.config/swify"
HOOKS="$HOME/.config/git/hooks"
mkdir -p "$CONFIG" "$HOOKS" "$CONFIG/audio"

cp "$(dirname "$0")/play-producer-tag.sh" "$CONFIG/play-producer-tag.sh"
chmod +x "$CONFIG/play-producer-tag.sh"

cat > "$HOOKS/pre-push" <<'HOOK'
#!/bin/sh
export SWIFY_AUDIO_DIR="$HOME/.config/swify/audio"
[ -x "$HOME/.config/swify/play-producer-tag.sh" ] && "$HOME/.config/swify/play-producer-tag.sh"
exit 0
HOOK
chmod +x "$HOOKS/pre-push"

current="$(git config --global --get core.hooksPath 2>/dev/null || true)"
if [ -z "$current" ] || [ "$current" = "$HOOKS" ]; then
  git config --global core.hooksPath "$HOOKS"
  echo "Global core.hooksPath → $HOOKS"
else
  echo "Note: core.hooksPath already set to: $current"
  echo "Add to your pre-push: SWIFY_AUDIO_DIR=~/.config/swify/audio ~/.config/swify/play-producer-tag.sh"
fi

echo "Producer tag armed. Optional clip: ~/.config/swify/audio/sai-producer-tag.m4a"
