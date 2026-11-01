#!/usr/bin/env bash
# Installs everything AI Fixer needs: system packages (GTK4 for Python, PipeWire tools), uv,
# and the optional local features (offline translation, dictation, text-to-speech) with their models.
# Usage: ./install-dependencies.sh [offline] [dictation] [tts]   (default: all of them)
#        ./install-dependencies.sh --system-only                 (only system packages + uv)
set -euo pipefail
cd "$(dirname "$0")"

features=("$@")
if [[ ${#features[@]} -eq 0 ]]; then
    features=(offline dictation tts)
elif [[ "${features[*]}" == "--system-only" ]]; then
    features=()
fi
for f in "${features[@]}"; do
    case "$f" in
        offline|dictation|tts) ;;
        *) echo "Unknown feature '$f'. Usage: $0 [offline] [dictation] [tts] | --system-only"; exit 1 ;;
    esac
done

echo "==> System packages"
if command -v apt-get >/dev/null; then
    sudo apt-get update -q
    sudo apt-get install -y python3 python3-gi gir1.2-gtk-4.0 pipewire-bin curl
elif command -v dnf >/dev/null; then
    sudo dnf install -y python3 python3-gobject gtk4 pipewire-utils curl
else
    echo "Unsupported package manager - install manually: python3, PyGObject, GTK 4, pw-play/pw-record (PipeWire), curl"
fi

if ! command -v uv >/dev/null; then
    echo "==> uv (https://docs.astral.sh/uv/)"
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
fi

for f in "${features[@]}"; do
    case "$f" in
        offline) echo "==> Offline translation"; ./setup-offline.sh ;;
        dictation) echo "==> Dictation"; ./setup-dictation.sh ;;
        tts) echo "==> Text-to-speech"; ./setup-tts.sh ;;
    esac
done

chmod +x ai_fixer.py
echo
echo "Done. Run ./ai_fixer.py, set the API key in Settings (⚙), and optionally ./install-shortcut.sh"
