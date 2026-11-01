#!/usr/bin/env bash
# Installs offline translation (EN <-> PL): small Python libs into ./.venv and OPUS-MT models (~80 MB each).
set -euo pipefail
cd "$(dirname "$0")"

command -v uv >/dev/null || { echo "uv is required (https://docs.astral.sh/uv/)"; exit 1; }
# Same interpreter as the GTK app, so compiled wheels (ctranslate2) match.
uv venv -q --allow-existing -p /usr/bin/python3 .venv
uv pip install -q --python .venv/bin/python ctranslate2 sacremoses subword-nmt sentencepiece
/usr/bin/python3 offline_translate.py
echo "Offline translation ready. Try: ./ai_fixer.py --translate-only"
