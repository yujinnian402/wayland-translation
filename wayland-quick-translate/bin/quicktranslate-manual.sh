#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
RUNNER="$SCRIPT_DIR/quicktranslate-run.sh"
INPUT_DIALOG="$SCRIPT_DIR/quicktranslate-manual-input.py"
MANUAL_LOG_FILE="${MANUAL_LOG_FILE:-/tmp/quicktranslate-manual.log}"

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

PYTHON_BIN="python3"
if command -v /usr/bin/python3 >/dev/null 2>&1; then
  PYTHON_BIN="/usr/bin/python3"
fi

set +e
{
  echo "===== $(date '+%F %T') quicktranslate-manual start ====="
} >>"$MANUAL_LOG_FILE" 2>/dev/null || true
INPUT_TEXT="$(QT_MANUAL_LOG_FILE="$MANUAL_LOG_FILE" "$PYTHON_BIN" "$INPUT_DIALOG" 2>>"$MANUAL_LOG_FILE")"
DIALOG_RC=$?
set -e

if [[ "$DIALOG_RC" -eq 1 ]]; then
  exit 0
fi

if [[ "$DIALOG_RC" -eq 10 ]]; then
  notify "Cannot open input dialog. Install python3-gi and gir1.2-gtk-3.0."
  exit 1
fi
if [[ "$DIALOG_RC" -eq 2 ]]; then
  notify "Input is empty."
  exit 0
fi
if [[ "$DIALOG_RC" -eq 3 ]]; then
  notify "Input too long. Please shorten and retry."
  exit 0
fi
if [[ -z "${INPUT_TEXT//[[:space:]]/}" ]]; then
  notify "Input is empty."
  exit 0
fi

"$RUNNER" --text "$INPUT_TEXT" --skip-stale-check
