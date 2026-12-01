#!/usr/bin/env bash
# Sets up voice typing into the focused window (voice_type.py): wl-clipboard, ydotool + its daemon, notify-send.
# Needs dictation (./setup-dictation.sh). Then register the shortcut: ./install-shortcut.sh --type pl
set -euo pipefail
cd "$(dirname "$0")"

missing=()
command -v wl-copy >/dev/null || missing+=(wl-clipboard)
command -v ydotool >/dev/null || missing+=(ydotool)
command -v notify-send >/dev/null || missing+=(libnotify-bin)
if [[ ${#missing[@]} -gt 0 ]]; then
    echo "==> Installing ${missing[*]}"
    sudo apt-get install -y "${missing[@]}"
fi

# ydotool emulates the keyboard through /dev/uinput (group "input"); it also lets voice_type.py check
# that the shortcut keys were released before pasting
if ! id -nG | grep -qw input; then
    echo "==> Adding $USER to the 'input' group (log out and back in afterwards)"
    sudo usermod -aG input "$USER"
fi

if pgrep -u "$USER" -x ydotoold >/dev/null; then
    echo "ydotoold is already running"
else
    echo "==> Starting the ydotoold user service"
    systemctl --user enable --now ydotool
fi
systemctl --user is-enabled ydotool >/dev/null 2>&1 || systemctl --user enable ydotool

chmod +x voice_type.py
echo "Voice typing ready. Register the shortcut: ./install-shortcut.sh --type pl   (or --type en)"
