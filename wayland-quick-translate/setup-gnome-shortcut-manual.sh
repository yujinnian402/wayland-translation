#!/usr/bin/env bash
set -euo pipefail

HOTKEY="${1:-<Alt>a}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMMAND_PATH="$SCRIPT_DIR/bin/quicktranslate-manual.sh"

BASE_SCHEMA="org.gnome.settings-daemon.plugins.media-keys"
KB_PATH="/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/quicktranslate-manual/"
KB_SCHEMA="org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:${KB_PATH}"

CURRENT_LIST="$(gsettings get "$BASE_SCHEMA" custom-keybindings)"
NEW_LIST="$(python3 - <<'PY' "$CURRENT_LIST" "$KB_PATH"
import ast, sys
raw = sys.argv[1].strip()
if raw.startswith('@as '):
    raw = raw[4:]
current = ast.literal_eval(raw)
path = sys.argv[2]
if path not in current:
    current.append(path)
print(str(current))
PY
)"

gsettings set "$BASE_SCHEMA" custom-keybindings "$NEW_LIST"
gsettings set "$KB_SCHEMA" name 'Quick Translate Manual Input'
gsettings set "$KB_SCHEMA" command "$COMMAND_PATH"
gsettings set "$KB_SCHEMA" binding "$HOTKEY"

echo "Configured GNOME manual-input shortcut: $HOTKEY"
echo "Command: $COMMAND_PATH"
