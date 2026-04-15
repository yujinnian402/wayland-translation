#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
RUNNER="$SCRIPT_DIR/quicktranslate-run.sh"

if [[ -f "$PROJECT_DIR/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$PROJECT_DIR/.env"
  set +a
fi

OCR_LANG="${OCR_LANG:-eng}"
OCR_PSM="${OCR_PSM:-6}"

notify() {
  notify-send "Quick Translate OCR" "$1"
}

if [[ ! -x "$RUNNER" ]]; then
  notify "Translator runner not found: $RUNNER"
  exit 1
fi

if ! command -v gnome-screenshot >/dev/null 2>&1; then
  notify "gnome-screenshot not found. Please install it first."
  exit 1
fi

if ! command -v tesseract >/dev/null 2>&1; then
  notify "tesseract not found. Install: sudo apt install tesseract-ocr tesseract-ocr-eng"
  exit 1
fi

TMP_DIR="$(mktemp -d)"
IMG="$TMP_DIR/shot.png"
TXT="$TMP_DIR/ocr.txt"
trap 'rm -rf "$TMP_DIR"' EXIT

notify "Select a region to OCR..."

# -a: area select, -f: output file
if ! gnome-screenshot -a -f "$IMG" >/dev/null 2>&1; then
  notify "Screenshot canceled."
  exit 0
fi

if [[ ! -s "$IMG" ]]; then
  notify "Empty screenshot."
  exit 0
fi

if ! tesseract "$IMG" stdout -l "$OCR_LANG" --psm "$OCR_PSM" >"$TXT" 2>/dev/null; then
  notify "OCR failed. Try another OCR_LANG or clearer screenshot."
  exit 1
fi

OCR_TEXT="$(cat "$TXT" 2>/dev/null || true)"
OCR_TEXT="${OCR_TEXT//$'\r'/}"

if [[ -z "${OCR_TEXT//[[:space:]]/}" ]]; then
  notify "No readable text found in screenshot."
  exit 0
fi

"$RUNNER" --text-file "$TXT" --skip-stale-check
