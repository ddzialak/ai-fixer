#!/usr/bin/env bash
# Installs text-to-speech (reading translations aloud): Piper into ./.venv and the voices (~60 MB each).
# Usage: ./setup-tts.sh [voice...]   (default pl_PL-gosia-medium en_US-lessac-medium, see tts.py)
set -euo pipefail
cd "$(dirname "$0")"

command -v uv >/dev/null || { echo "uv is required (https://docs.astral.sh/uv/)"; exit 1; }
command -v pw-play >/dev/null || { echo "pw-play is required: sudo apt install pipewire-bin"; exit 1; }
# Same interpreter as the GTK app, so compiled wheels (onnxruntime) match.
uv venv -q --allow-existing -p /usr/bin/python3 .venv
uv pip install -q --python .venv/bin/python piper-tts
/usr/bin/python3 tts.py "$@"
echo "Text-to-speech ready. Enable it with the 🔊 button in AI Fixer."
