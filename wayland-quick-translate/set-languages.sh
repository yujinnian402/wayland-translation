#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 2 ]]; then
  echo "Usage: $0 en zh-CN"
  exit 1
fi

EXT_SCHEMA_DIR="$HOME/.local/share/gnome-shell/extensions/quicktranslate@codex.local/schemas"
if [[ ! -f "$EXT_SCHEMA_DIR/gschemas.compiled" ]]; then
  echo "Schema not found. Run ./install.sh first."
  exit 1
fi

GSETTINGS_SCHEMA_DIR="$EXT_SCHEMA_DIR" \
  gsettings set org.gnome.shell.extensions.quicktranslate source-lang "$1"
GSETTINGS_SCHEMA_DIR="$EXT_SCHEMA_DIR" \
  gsettings set org.gnome.shell.extensions.quicktranslate target-lang "$2"

echo "Language pair updated: $1 -> $2"
