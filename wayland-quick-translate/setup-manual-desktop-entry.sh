#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESKTOP_DIR="${HOME}/.local/share/applications"
DESKTOP_ID="quicktranslate-manual-input.desktop"
DESKTOP_PATH="${DESKTOP_DIR}/${DESKTOP_ID}"
COMMAND_PATH="${SCRIPT_DIR}/bin/quicktranslate-manual.sh"

mkdir -p "$DESKTOP_DIR"

cat >"$DESKTOP_PATH" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=Quick Translate Manual Input
Comment=Open manual input translation dialog
Exec=${COMMAND_PATH}
Terminal=false
StartupNotify=true
NoDisplay=true
Categories=Utility;
EOF

update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true

echo "Installed desktop entry: $DESKTOP_PATH"
echo "Desktop ID: $DESKTOP_ID"
