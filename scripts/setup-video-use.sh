#!/usr/bin/env bash
# Set up browser-use/video-use (conversation-driven video editor skill).
# Idempotent — safe to re-run. See https://github.com/browser-use/video-use
set -euo pipefail

CLONE_DIR="${VIDEO_USE_DIR:-$HOME/Developer/video-use}"

# 1. Clone (or update) the repo at a stable path
if [ -d "$CLONE_DIR/.git" ]; then
  git -C "$CLONE_DIR" pull --ff-only
else
  mkdir -p "$(dirname "$CLONE_DIR")"
  git clone https://github.com/browser-use/video-use "$CLONE_DIR"
fi

# 2. Python dependencies (requires Python >= 3.10)
cd "$CLONE_DIR"
if command -v uv >/dev/null; then
  uv sync
else
  pip install -e .
fi

# 3. ffmpeg / ffprobe (hard requirements)
if ! command -v ffmpeg >/dev/null; then
  if command -v apt-get >/dev/null; then
    apt-get update -qq && apt-get install -y ffmpeg
  elif command -v brew >/dev/null; then
    brew install ffmpeg
  else
    echo "Install ffmpeg manually: https://ffmpeg.org/download.html" >&2
    exit 1
  fi
fi

# 4. Register as a Claude Code skill (whole directory, so helpers/ sits next to SKILL.md)
mkdir -p "$HOME/.claude/skills"
ln -sfn "$CLONE_DIR" "$HOME/.claude/skills/video-use"

# 5. ElevenLabs API key for transcription (Scribe)
if [ ! -f "$CLONE_DIR/.env" ]; then
  cp "$CLONE_DIR/.env.example" "$CLONE_DIR/.env"
  chmod 600 "$CLONE_DIR/.env"
fi
if ! grep -q '^ELEVENLABS_API_KEY=..' "$CLONE_DIR/.env" 2>/dev/null && [ -z "${ELEVENLABS_API_KEY:-}" ]; then
  echo "NOTE: no ElevenLabs API key set — transcription won't work until you add one." >&2
  echo "      Get a key at https://elevenlabs.io/app/settings/api-keys and put it in $CLONE_DIR/.env" >&2
fi

# 6. Verify
ffprobe -version | head -1
if command -v uv >/dev/null; then
  (cd "$CLONE_DIR" && uv run python helpers/timeline_view.py --help >/dev/null)
else
  python3 "$CLONE_DIR/helpers/timeline_view.py" --help >/dev/null
fi
echo "video-use installed at $CLONE_DIR and registered as a Claude Code skill."
