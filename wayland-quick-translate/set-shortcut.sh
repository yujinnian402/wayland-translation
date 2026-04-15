#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 '<Ctrl>z'"
  exit 1
fi

EXT_SCHEMA_DIR="$HOME/.local/share/gnome-shell/extensions/quicktranslate@codex.local/schemas"
if [[ ! -f "$EXT_SCHEMA_DIR/gschemas.compiled" ]]; then
  echo "Schema not found. Run ./install.sh first."
  exit 1
fi

GSETTINGS_SCHEMA_DIR="$EXT_SCHEMA_DIR" \
  gsettings set org.gnome.shell.extensions.quicktranslate translate-shortcut "['$1']"
echo "Shortcut updated to: $1"
