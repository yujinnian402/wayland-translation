#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
RUNNER="$SCRIPT_DIR/quicktranslate-run.sh"
INPUT_DIALOG="$SCRIPT_DIR/quicktranslate-manual-input.py"

notify() {
  notify-send "Quick Translate" "$1"
}

if [[ -f "$PROJECT_DIR/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$PROJECT_DIR/.env"
  set +a
fi

if [[ ! -x "$RUNNER" ]]; then
  notify "Translator runner not found: $RUNNER"
  exit 1
fi

if [[ ! -f "$INPUT_DIALOG" ]]; then
  notify "Manual input dialog script not found: $INPUT_DIALOG"
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  notify "python3 not found."
  exit 1
fi

set +e
INPUT_TEXT="$(python3 "$INPUT_DIALOG")"
DIALOG_RC=$?
set -e

if [[ "$DIALOG_RC" -eq 1 ]]; then
  exit 0
fi

if [[ "$DIALOG_RC" -eq 2 || -z "${INPUT_TEXT//[[:space:]]/}" ]]; then
  notify "Input is empty."
  exit 0
fi

"$RUNNER" --text "$INPUT_TEXT" --skip-stale-check
