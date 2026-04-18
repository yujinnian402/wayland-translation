#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
RUNNER="$SCRIPT_DIR/quicktranslate-run.sh"
RENDERER="$SCRIPT_DIR/quicktranslate-ocr-render.py"
WINDOW_SCRIPT="$SCRIPT_DIR/quicktranslate-window.py"
DAEMON_SCRIPT="$SCRIPT_DIR/quicktranslate-ocr-daemon.py"
CLIENT_SCRIPT="$SCRIPT_DIR/quicktranslate-ocr-client.py"

if [[ -f "$PROJECT_DIR/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$PROJECT_DIR/.env"
  set +a
fi

OCR_LANG="${OCR_LANG:-eng}"
OCR_BACKEND="${OCR_BACKEND:-auto}" # auto | paddle | tesseract
OCR_PADDLE_LANG="${OCR_PADDLE_LANG:-}"
OCR_PADDLE_OCR_VERSION="${OCR_PADDLE_OCR_VERSION:-PP-OCRv4}"
OCR_PSM="${OCR_PSM:-6}"
OCR_SCALE="${OCR_SCALE:-2}"
OCR_CAPTURE_MODE="${OCR_CAPTURE_MODE:-area}" # area | interactive
OCR_OVERLAY_CONF_THRESHOLD="${OCR_OVERLAY_CONF_THRESHOLD:-35}"
OCR_OVERLAY_MIN_CHARS="${OCR_OVERLAY_MIN_CHARS:-2}"
OCR_OVERLAY_PADDING="${OCR_OVERLAY_PADDING:-2}"
OCR_IMAGE_CACHE_DIR="${OCR_IMAGE_CACHE_DIR:-/tmp/quicktranslate-ocr-cache}"
OCR_IMAGE_TTL_SECONDS="${OCR_IMAGE_TTL_SECONDS:-3600}"
OCR_OVERLAY_MIN_BOX_WIDTH="${OCR_OVERLAY_MIN_BOX_WIDTH:-24}"
OCR_OVERLAY_MIN_BOX_HEIGHT="${OCR_OVERLAY_MIN_BOX_HEIGHT:-12}"
OCR_OVERLAY_MIN_SEGMENT_CHARS="${OCR_OVERLAY_MIN_SEGMENT_CHARS:-3}"
OCR_OVERLAY_MAX_WORDS_PER_SEGMENT="${OCR_OVERLAY_MAX_WORDS_PER_SEGMENT:-6}"
OCR_OVERLAY_DEDUPE_OVERLAP="${OCR_OVERLAY_DEDUPE_OVERLAP:-0.72}"
OCR_INPAINT_RADIUS="${OCR_INPAINT_RADIUS:-3}"
OCR_PYTHON="${OCR_PYTHON:-}"
OCR_MODEL_CACHE_DIR="${OCR_MODEL_CACHE_DIR:-$PROJECT_DIR/.ocr-model-cache}"
OCR_PADDLE_DISABLE_SOURCE_CHECK="${OCR_PADDLE_DISABLE_SOURCE_CHECK:-True}"
OCR_PADDLE_MODEL_SOURCE="${OCR_PADDLE_MODEL_SOURCE:-bos}" # bos | huggingface | modelscope | aistudio
OCR_PADDLE_CACHE_HOME="${OCR_PADDLE_CACHE_HOME:-$OCR_MODEL_CACHE_DIR/paddlex}"
OCR_RENDER_TIMEOUT_SECONDS="${OCR_RENDER_TIMEOUT_SECONDS:-35}"
OCR_LOG_FILE="${OCR_LOG_FILE:-/tmp/quicktranslate-ocr.log}"
OCR_DAEMON_ENABLED="${OCR_DAEMON_ENABLED:-true}"
OCR_DAEMON_SOCKET="${OCR_DAEMON_SOCKET:-/tmp/quicktranslate-ocr-daemon.sock}"
OCR_DAEMON_IDLE_SECONDS="${OCR_DAEMON_IDLE_SECONDS:-900}"
OCR_DAEMON_START_TIMEOUT_SECONDS="${OCR_DAEMON_START_TIMEOUT_SECONDS:-8}"

if [[ -z "${OCR_PYTHON}" ]]; then
  if [[ -x "$PROJECT_DIR/venv/bin/python" ]]; then
    OCR_PYTHON="$PROJECT_DIR/venv/bin/python"
  else
    OCR_PYTHON="python3"
  fi
fi

mkdir -p \
  "$OCR_MODEL_CACHE_DIR/modelscope" \
  "$OCR_MODEL_CACHE_DIR/hf" \
  "$OCR_MODEL_CACHE_DIR/xdg" \
  "$OCR_PADDLE_CACHE_HOME"

notify() {
  notify-send "Quick Translate OCR" "$1"
}

append_log() {
  local log_path="$1"
  {
    echo "===== $(date '+%F %T') ====="
    cat "$log_path"
    echo
  } >>"$OCR_LOG_FILE" 2>/dev/null || true
}

daemon_ping() {
  "$OCR_PYTHON" "$CLIENT_SCRIPT" \
    --socket "$OCR_DAEMON_SOCKET" \
    --timeout 1.5 \
    --request '{"command":"ping"}' >/dev/null 2>&1
}

start_daemon_if_needed() {
  [[ "$OCR_DAEMON_ENABLED" == "true" ]] || return 1
  [[ -f "$DAEMON_SCRIPT" && -f "$CLIENT_SCRIPT" ]] || return 1

  if daemon_ping; then
    return 0
  fi

  PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="$OCR_PADDLE_DISABLE_SOURCE_CHECK" \
    PADDLE_PDX_MODEL_SOURCE="$OCR_PADDLE_MODEL_SOURCE" \
    PADDLE_PDX_CACHE_HOME="$OCR_PADDLE_CACHE_HOME" \
    MODELSCOPE_CACHE="$OCR_MODEL_CACHE_DIR/modelscope" \
    HF_HOME="$OCR_MODEL_CACHE_DIR/hf" \
    XDG_CACHE_HOME="$OCR_MODEL_CACHE_DIR/xdg" \
    nohup "$OCR_PYTHON" "$DAEMON_SCRIPT" \
      --socket "$OCR_DAEMON_SOCKET" \
      --renderer "$RENDERER" \
      --idle-seconds "$OCR_DAEMON_IDLE_SECONDS" >>"$OCR_LOG_FILE" 2>&1 &

  local waited=0
  while (( waited < OCR_DAEMON_START_TIMEOUT_SECONDS * 10 )); do
    if daemon_ping; then
      return 0
    fi
    sleep 0.1
    ((waited++))
  done
  return 1
}

run_renderer_via_daemon() {
  local backend="$1"
  local log_path="$2"
  local req_file="$TMP_DIR/daemon-request.json"

  QT_REQ_FILE="$req_file" \
  QT_INPUT_IMAGE="$IMG" \
  QT_OUTPUT_IMAGE="$OVERLAY_IMG" \
  QT_SOURCE_TEXT_OUTPUT="$SRC_TXT" \
  QT_TRANSLATED_TEXT_OUTPUT="$TR_TXT" \
  QT_RUNNER="$RUNNER" \
  QT_BACKEND="$backend" \
  QT_OCR_LANG="$OCR_LANG" \
  QT_PADDLE_LANG="$OCR_PADDLE_LANG" \
  QT_PADDLE_OCR_VERSION="$OCR_PADDLE_OCR_VERSION" \
  QT_OCR_PSM="$OCR_PSM" \
  QT_OCR_SCALE="$OCR_SCALE" \
  QT_CONF_THRESHOLD="$OCR_OVERLAY_CONF_THRESHOLD" \
  QT_MIN_CHARS="$OCR_OVERLAY_MIN_CHARS" \
  QT_PADDING="$OCR_OVERLAY_PADDING" \
  QT_MIN_BOX_WIDTH="$OCR_OVERLAY_MIN_BOX_WIDTH" \
  QT_MIN_BOX_HEIGHT="$OCR_OVERLAY_MIN_BOX_HEIGHT" \
  QT_MIN_SEGMENT_CHARS="$OCR_OVERLAY_MIN_SEGMENT_CHARS" \
  QT_MAX_WORDS_PER_SEGMENT="$OCR_OVERLAY_MAX_WORDS_PER_SEGMENT" \
  QT_DEDUPE_OVERLAP="$OCR_OVERLAY_DEDUPE_OVERLAP" \
  QT_INPAINT_RADIUS="$OCR_INPAINT_RADIUS" \
  QT_ENV_DISABLE_SOURCE_CHECK="$OCR_PADDLE_DISABLE_SOURCE_CHECK" \
  QT_ENV_MODEL_SOURCE="$OCR_PADDLE_MODEL_SOURCE" \
  QT_ENV_CACHE_HOME="$OCR_PADDLE_CACHE_HOME" \
  QT_ENV_MODELSCOPE_CACHE="$OCR_MODEL_CACHE_DIR/modelscope" \
  QT_ENV_HF_HOME="$OCR_MODEL_CACHE_DIR/hf" \
  QT_ENV_XDG_CACHE="$OCR_MODEL_CACHE_DIR/xdg" \
  "$OCR_PYTHON" - <<'PY'
import json
import os

req = {
    "input_image": os.environ["QT_INPUT_IMAGE"],
    "output_image": os.environ["QT_OUTPUT_IMAGE"],
    "source_text_output": os.environ["QT_SOURCE_TEXT_OUTPUT"],
    "translated_text_output": os.environ["QT_TRANSLATED_TEXT_OUTPUT"],
    "runner": os.environ["QT_RUNNER"],
    "backend": os.environ["QT_BACKEND"],
    "ocr_lang": os.environ["QT_OCR_LANG"],
    "paddle_lang": os.environ.get("QT_PADDLE_LANG", ""),
    "paddle_ocr_version": os.environ.get("QT_PADDLE_OCR_VERSION", "PP-OCRv4"),
    "ocr_psm": os.environ.get("QT_OCR_PSM", "6"),
    "ocr_scale": int(os.environ.get("QT_OCR_SCALE", "2")),
    "conf_threshold": float(os.environ.get("QT_CONF_THRESHOLD", "35")),
    "min_chars": int(os.environ.get("QT_MIN_CHARS", "2")),
    "padding": int(os.environ.get("QT_PADDING", "2")),
    "min_box_width": int(os.environ.get("QT_MIN_BOX_WIDTH", "24")),
    "min_box_height": int(os.environ.get("QT_MIN_BOX_HEIGHT", "12")),
    "min_segment_chars": int(os.environ.get("QT_MIN_SEGMENT_CHARS", "3")),
    "max_words_per_segment": int(os.environ.get("QT_MAX_WORDS_PER_SEGMENT", "8")),
    "dedupe_overlap": float(os.environ.get("QT_DEDUPE_OVERLAP", "0.72")),
    "inpaint_radius": int(os.environ.get("QT_INPAINT_RADIUS", "3")),
    "env": {
        "PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK": os.environ.get("QT_ENV_DISABLE_SOURCE_CHECK", "True"),
        "PADDLE_PDX_MODEL_SOURCE": os.environ.get("QT_ENV_MODEL_SOURCE", "bos"),
        "PADDLE_PDX_CACHE_HOME": os.environ.get("QT_ENV_CACHE_HOME", ""),
        "MODELSCOPE_CACHE": os.environ.get("QT_ENV_MODELSCOPE_CACHE", ""),
        "HF_HOME": os.environ.get("QT_ENV_HF_HOME", ""),
        "XDG_CACHE_HOME": os.environ.get("QT_ENV_XDG_CACHE", ""),
    },
}

with open(os.environ["QT_REQ_FILE"], "w", encoding="utf-8") as f:
    json.dump(req, f, ensure_ascii=False)
PY

  "$OCR_PYTHON" "$CLIENT_SCRIPT" \
    --socket "$OCR_DAEMON_SOCKET" \
    --timeout "$OCR_RENDER_TIMEOUT_SECONDS" \
    --request-file "$req_file" >"$log_path" 2>&1
}

run_renderer() {
  local backend="$1"
  local log_path="$2"

  : >"$log_path"

  if [[ "$OCR_DAEMON_ENABLED" == "true" ]] && start_daemon_if_needed; then
    if run_renderer_via_daemon "$backend" "$log_path"; then
      return 0
    fi
    echo "[quicktranslate] daemon request failed, fallback local process" >>"$log_path"
  fi

  local base_cmd=(
    "$OCR_PYTHON" "$RENDERER"
    --input-image "$IMG"
    --output-image "$OVERLAY_IMG"
    --source-text-output "$SRC_TXT"
    --translated-text-output "$TR_TXT"
    --runner "$RUNNER"
    --backend "$backend"
    --ocr-lang "$OCR_LANG"
    --paddle-lang "$OCR_PADDLE_LANG"
    --paddle-ocr-version "$OCR_PADDLE_OCR_VERSION"
    --ocr-psm "$OCR_PSM"
    --ocr-scale "$OCR_SCALE"
    --conf-threshold "$OCR_OVERLAY_CONF_THRESHOLD"
    --min-chars "$OCR_OVERLAY_MIN_CHARS"
    --padding "$OCR_OVERLAY_PADDING"
    --min-box-width "$OCR_OVERLAY_MIN_BOX_WIDTH"
    --min-box-height "$OCR_OVERLAY_MIN_BOX_HEIGHT"
    --min-segment-chars "$OCR_OVERLAY_MIN_SEGMENT_CHARS"
    --max-words-per-segment "$OCR_OVERLAY_MAX_WORDS_PER_SEGMENT"
    --dedupe-overlap "$OCR_OVERLAY_DEDUPE_OVERLAP"
    --inpaint-radius "$OCR_INPAINT_RADIUS"
  )

  if command -v timeout >/dev/null 2>&1; then
    PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="$OCR_PADDLE_DISABLE_SOURCE_CHECK" \
      PADDLE_PDX_MODEL_SOURCE="$OCR_PADDLE_MODEL_SOURCE" \
      PADDLE_PDX_CACHE_HOME="$OCR_PADDLE_CACHE_HOME" \
      MODELSCOPE_CACHE="$OCR_MODEL_CACHE_DIR/modelscope" \
      HF_HOME="$OCR_MODEL_CACHE_DIR/hf" \
      XDG_CACHE_HOME="$OCR_MODEL_CACHE_DIR/xdg" \
      timeout --foreground "${OCR_RENDER_TIMEOUT_SECONDS}s" \
      "${base_cmd[@]}" >"$log_path" 2>&1
  else
    PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="$OCR_PADDLE_DISABLE_SOURCE_CHECK" \
      PADDLE_PDX_MODEL_SOURCE="$OCR_PADDLE_MODEL_SOURCE" \
      PADDLE_PDX_CACHE_HOME="$OCR_PADDLE_CACHE_HOME" \
      MODELSCOPE_CACHE="$OCR_MODEL_CACHE_DIR/modelscope" \
      HF_HOME="$OCR_MODEL_CACHE_DIR/hf" \
      XDG_CACHE_HOME="$OCR_MODEL_CACHE_DIR/xdg" \
      "${base_cmd[@]}" >"$log_path" 2>&1
  fi
}

if [[ ! -x "$RUNNER" ]]; then
  notify "Translator runner not found: $RUNNER"
  exit 1
fi

if [[ ! -f "$RENDERER" ]]; then
  notify "OCR renderer not found: $RENDERER"
  exit 1
fi

if [[ ! -f "$WINDOW_SCRIPT" ]]; then
  notify "Window script not found: $WINDOW_SCRIPT"
  exit 1
fi

if [[ "$OCR_DAEMON_ENABLED" == "true" ]]; then
  if [[ ! -f "$DAEMON_SCRIPT" || ! -f "$CLIENT_SCRIPT" ]]; then
    notify "OCR daemon scripts missing. Disable OCR_DAEMON_ENABLED or restore scripts."
    exit 1
  fi
fi

if ! command -v gnome-screenshot >/dev/null 2>&1; then
  notify "gnome-screenshot not found. Please install it first."
  exit 1
fi

if [[ "$OCR_BACKEND" != "paddle" ]] && ! command -v tesseract >/dev/null 2>&1; then
  notify "tesseract not found. Install: sudo apt install tesseract-ocr tesseract-ocr-eng"
  exit 1
fi

TMP_DIR="$(mktemp -d)"
IMG="$TMP_DIR/shot.png"
OVERLAY_IMG="$TMP_DIR/overlay.png"
SRC_TXT="$TMP_DIR/source-lines.txt"
TR_TXT="$TMP_DIR/translated-lines.txt"
trap 'rm -rf "$TMP_DIR"' EXIT

notify "Select a region to OCR..."

if [[ "$OCR_CAPTURE_MODE" == "interactive" ]]; then
  if ! gnome-screenshot -i -f "$IMG" >/dev/null 2>&1; then
    notify "Screenshot canceled."
    exit 0
  fi
else
  if ! gnome-screenshot -a -f "$IMG" >/dev/null 2>&1; then
    notify "Screenshot canceled."
    exit 0
  fi
fi

if [[ ! -s "$IMG" ]]; then
  notify "Empty screenshot."
  exit 0
fi

notify "OCR processing..."

RENDER_LOG="$TMP_DIR/renderer.log"
set +e
run_renderer "$OCR_BACKEND" "$RENDER_LOG"
RENDER_RC=$?
set -e
append_log "$RENDER_LOG"

if [[ "$RENDER_RC" -ne 0 ]]; then
  NEED_TESSERACT_FALLBACK=0

  if [[ "$RENDER_RC" -eq 124 || "$RENDER_RC" -eq 137 ]]; then
    if [[ "$OCR_BACKEND" != "tesseract" ]]; then
      NEED_TESSERACT_FALLBACK=1
      notify "Paddle OCR timeout (${OCR_RENDER_TIMEOUT_SECONDS}s), fallback to tesseract..."
    fi
  elif [[ "$OCR_BACKEND" != "tesseract" ]]; then
    NEED_TESSERACT_FALLBACK=1
    notify "Paddle OCR failed, fallback to tesseract..."
  fi

  if [[ "$NEED_TESSERACT_FALLBACK" -eq 1 ]]; then
    set +e
    run_renderer "tesseract" "$RENDER_LOG"
    RENDER_RC=$?
    set -e
    append_log "$RENDER_LOG"
  fi

  if [[ "$RENDER_RC" -ne 0 ]]; then
    notify "OCR render failed. Check log: $OCR_LOG_FILE"
    exit 1
  fi
fi

TR_TEXT="$(cat "$TR_TXT" 2>/dev/null || true)"
if [[ -z "${TR_TEXT//[[:space:]]/}" ]]; then
  notify "No readable English text found for overlay translation."
  exit 0
fi

# Persist images for the window process; temp dir is removed on script exit.
mkdir -p "$OCR_IMAGE_CACHE_DIR"
STAMP="$(date +%s)"
RAND_SUFFIX="$(printf '%04d' $((RANDOM % 10000)))"
PERSIST_SRC_IMG="$OCR_IMAGE_CACHE_DIR/src-${STAMP}-${RAND_SUFFIX}.png"
PERSIST_TR_IMG="$OCR_IMAGE_CACHE_DIR/tr-${STAMP}-${RAND_SUFFIX}.png"
cp -f "$IMG" "$PERSIST_SRC_IMG"
cp -f "$OVERLAY_IMG" "$PERSIST_TR_IMG"

# Best-effort cleanup of old cached images.
find "$OCR_IMAGE_CACHE_DIR" -type f -name '*.png' -mmin +"$((OCR_IMAGE_TTL_SECONDS / 60))" -delete >/dev/null 2>&1 || true

SRC_B64="$(base64 -w0 "$SRC_TXT")"
TR_B64="$(base64 -w0 "$TR_TXT")"

nohup python3 "$WINDOW_SCRIPT" \
  --source-b64 "$SRC_B64" \
  --translated-b64 "$TR_B64" \
  --source-image-file "$PERSIST_SRC_IMG" \
  --translated-image-file "$PERSIST_TR_IMG" >/dev/null 2>&1 &
