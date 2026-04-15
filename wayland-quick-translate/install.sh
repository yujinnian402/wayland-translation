#!/usr/bin/env bash
set -euo pipefail

EXT_DIR="$HOME/.local/share/gnome-shell/extensions/quicktranslate@codex.local"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

mkdir -p "$EXT_DIR"
cp -f "$SCRIPT_DIR/metadata.json" "$EXT_DIR/"
cp -f "$SCRIPT_DIR/extension.js" "$EXT_DIR/"
mkdir -p "$EXT_DIR/schemas"
cp -f "$SCRIPT_DIR/schemas/org.gnome.shell.extensions.quicktranslate.gschema.xml" "$EXT_DIR/schemas/"

glib-compile-schemas --strict "$EXT_DIR/schemas"

echo "Installed extension to: $EXT_DIR"
echo "Next steps:"
echo "1) Enable extension: gnome-extensions enable quicktranslate@codex.local"
echo "2) Restart GNOME Shell session (logout/login) if keybinding does not work immediately"
