#!/usr/bin/env bash
# Registers a GNOME custom keyboard shortcut that launches AI Fixer.
# Usage: ./install-shortcut.sh ["<Ctrl><Alt>a"]                    - main window (correct/shorten/improve)
#        ./install-shortcut.sh --translate-only ["<Ctrl><Alt>s"]   - quick (offline) translation window
#        ./install-shortcut.sh --dictate pl ["<Ctrl><Alt>p"]       - dictate in Polish (+ English translation)
#        ./install-shortcut.sh --dictate en ["<Ctrl><Alt>e"]       - dictate in English (+ Polish translation)
#        ./install-shortcut.sh --type pl ["<Ctrl><Alt>v"]          - voice typing into the focused window (Polish)
#        ./install-shortcut.sh --type en ["<Ctrl><Alt><Shift>v"]   - voice typing into the focused window (English)
#        (press the dictation / voice typing shortcut once to start recording, again to stop)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$HERE/ai_fixer.py"
if [[ "${1:-}" == "--type" ]]; then
    LANG_CODE="${2:-}"
    case "$LANG_CODE" in
        pl) BINDING="${3:-<Ctrl><Alt>v}"; NAME="AI Fixer - Voice typing (Polish)" ;;
        en) BINDING="${3:-<Ctrl><Alt><Shift>v}"; NAME="AI Fixer - Voice typing (English)" ;;
        *) echo "Usage: $0 --type pl|en [binding]"; exit 1 ;;
    esac
    APP="$HERE/voice_type.py"
    COMMAND="$APP $LANG_CODE"
    SLOT_ID="ai-fixer-type-$LANG_CODE"
elif [[ "${1:-}" == "--translate-only" ]]; then
    BINDING="${2:-<Ctrl><Alt>s}"
    COMMAND="$APP --translate-only"
    NAME="AI Fixer - Translate"
    SLOT_ID="ai-fixer-translate"
elif [[ "${1:-}" == "--dictate" ]]; then
    LANG_CODE="${2:-}"
    case "$LANG_CODE" in
        pl) BINDING="${3:-<Ctrl><Alt>p}"; NAME="AI Fixer - Dictate (Polish)" ;;
        en) BINDING="${3:-<Ctrl><Alt>e}"; NAME="AI Fixer - Dictate (English)" ;;
        *) echo "Usage: $0 --dictate pl|en [binding]"; exit 1 ;;
    esac
    COMMAND="$APP --dictate $LANG_CODE"
    SLOT_ID="ai-fixer-dictate-$LANG_CODE"
else
    BINDING="${1:-<Ctrl><Alt>a}"
    COMMAND="$APP"
    NAME="AI Fixer"
    SLOT_ID="ai-fixer"
fi

SCHEMA="org.gnome.settings-daemon.plugins.media-keys"
KEY_SCHEMA="$SCHEMA.custom-keybinding"
SLOT="/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/$SLOT_ID/"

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

gsettings set "$KEY_SCHEMA:$SLOT" name "$NAME"
gsettings set "$KEY_SCHEMA:$SLOT" command "$COMMAND"
gsettings set "$KEY_SCHEMA:$SLOT" binding "$BINDING"

echo "Shortcut $BINDING -> $COMMAND registered."
echo "You can change it in Settings > Keyboard > Keyboard Shortcuts > Custom Shortcuts."
