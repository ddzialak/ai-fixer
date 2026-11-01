#!/usr/bin/env bash
# Installs dictation (local Whisper speech-to-text): faster-whisper + CUDA libs into ./.venv and the model (~1.6 GB).
# Usage: ./setup-dictation.sh [model]   (default large-v3-turbo; smaller/faster: small, medium)
set -euo pipefail
cd "$(dirname "$0")"

command -v uv >/dev/null || { echo "uv is required (https://docs.astral.sh/uv/)"; exit 1; }
command -v pw-record >/dev/null || { echo "pw-record is required: sudo apt install pipewire-bin"; exit 1; }
# Same interpreter as the GTK app, so compiled wheels (ctranslate2) match.
uv venv -q --allow-existing -p /usr/bin/python3 .venv
pkgs=(faster-whisper)
# GPU: cuBLAS / cuDNN for CTranslate2 from pip (no system CUDA toolkit needed)
command -v nvidia-smi >/dev/null && pkgs+=(nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*")
uv pip install -q --python .venv/bin/python "${pkgs[@]}"
/usr/bin/python3 dictation.py "$@"
echo "Dictation ready. Try: ./ai_fixer.py --dictate pl   (and ./install-shortcut.sh --dictate pl)"
