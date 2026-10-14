#!/usr/bin/env bash
# Registers a GNOME custom keyboard shortcut that launches AI Fixer.
# Usage: ./install-shortcut.sh ["<Ctrl><Alt>a"]
set -euo pipefail

BINDING="${1:-<Ctrl><Alt>a}"
APP="$(cd "$(dirname "$0")" && pwd)/ai_fixer.py"
SCHEMA="org.gnome.settings-daemon.plugins.media-keys"
KEY_SCHEMA="$SCHEMA.custom-keybinding"
BASE="/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings"
SLOT="$BASE/ai-fixer/"

chmod +x "$APP"

current="$(gsettings get "$SCHEMA" custom-keybindings)"
if [[ "$current" != *"$SLOT"* ]]; then
    new="$(python3 -c '
import ast, sys
cur = sys.argv[1].removeprefix("@as ")
lst = ast.literal_eval(cur) if cur.strip() else []
lst.append(sys.argv[2])
print(str(lst))
' "$current" "$SLOT")"
    gsettings set "$SCHEMA" custom-keybindings "$new"
fi

gsettings set "$KEY_SCHEMA:$SLOT" name "AI Fixer"
gsettings set "$KEY_SCHEMA:$SLOT" command "$APP"
gsettings set "$KEY_SCHEMA:$SLOT" binding "$BINDING"

echo "Shortcut $BINDING -> $APP registered."
echo "You can change it in Settings > Keyboard > Keyboard Shortcuts > Custom Shortcuts."
