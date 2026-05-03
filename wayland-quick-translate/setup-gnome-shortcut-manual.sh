#!/usr/bin/env bash
set -euo pipefail

HOTKEY="${1:-<Alt>a}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SETUP_DESKTOP_ENTRY="$SCRIPT_DIR/setup-manual-desktop-entry.sh"
DESKTOP_ID="quicktranslate-manual-input"
COMMAND_PATH="gtk-launch ${DESKTOP_ID}"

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

if [[ -x "$SETUP_DESKTOP_ENTRY" ]]; then
  "$SETUP_DESKTOP_ENTRY"
else
  echo "Missing executable: $SETUP_DESKTOP_ENTRY" >&2
  exit 1
fi

gsettings set "$BASE_SCHEMA" custom-keybindings "$NEW_LIST"
gsettings set "$KB_SCHEMA" name 'Quick Translate Manual Input'
gsettings set "$KB_SCHEMA" command "$COMMAND_PATH"
gsettings set "$KB_SCHEMA" binding "$HOTKEY"

echo "Configured GNOME manual-input shortcut: $HOTKEY"
echo "Command: $COMMAND_PATH"
