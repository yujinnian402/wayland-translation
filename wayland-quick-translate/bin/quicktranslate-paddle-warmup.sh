#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

if [[ -f "$PROJECT_DIR/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$PROJECT_DIR/.env"
  set +a
fi

OCR_PYTHON="${OCR_PYTHON:-}"
OCR_PADDLE_LANG="${OCR_PADDLE_LANG:-en}"
OCR_PADDLE_OCR_VERSION="${OCR_PADDLE_OCR_VERSION:-PP-OCRv4}"
OCR_MODEL_CACHE_DIR="${OCR_MODEL_CACHE_DIR:-$PROJECT_DIR/.ocr-model-cache}"
OCR_PADDLE_CACHE_HOME="${OCR_PADDLE_CACHE_HOME:-$OCR_MODEL_CACHE_DIR/paddlex}"
OCR_PADDLE_DISABLE_SOURCE_CHECK="${OCR_PADDLE_DISABLE_SOURCE_CHECK:-True}"
OCR_PADDLE_MODEL_SOURCE="${OCR_PADDLE_MODEL_SOURCE:-bos}" # bos | huggingface | modelscope | aistudio
OCR_PADDLE_WARMUP_TIMEOUT_SECONDS="${OCR_PADDLE_WARMUP_TIMEOUT_SECONDS:-600}"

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

echo "[quicktranslate] paddle warmup start"
echo "python: $OCR_PYTHON"
echo "lang: $OCR_PADDLE_LANG"
echo "ocr version: $OCR_PADDLE_OCR_VERSION"
echo "model source: $OCR_PADDLE_MODEL_SOURCE"
echo "cache home: $OCR_PADDLE_CACHE_HOME"
echo "timeout: ${OCR_PADDLE_WARMUP_TIMEOUT_SECONDS}s"

if command -v timeout >/dev/null 2>&1; then
  PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="$OCR_PADDLE_DISABLE_SOURCE_CHECK" \
    PADDLE_PDX_MODEL_SOURCE="$OCR_PADDLE_MODEL_SOURCE" \
    PADDLE_PDX_CACHE_HOME="$OCR_PADDLE_CACHE_HOME" \
    MODELSCOPE_CACHE="$OCR_MODEL_CACHE_DIR/modelscope" \
    HF_HOME="$OCR_MODEL_CACHE_DIR/hf" \
    XDG_CACHE_HOME="$OCR_MODEL_CACHE_DIR/xdg" \
    timeout --foreground "${OCR_PADDLE_WARMUP_TIMEOUT_SECONDS}s" \
    "$OCR_PYTHON" - "$OCR_PADDLE_LANG" "$OCR_PADDLE_OCR_VERSION" <<'PY'
import os
import sys
import tempfile

import cv2
import numpy as np
from paddleocr import PaddleOCR

lang = sys.argv[1]
ocr_version = sys.argv[2]

ocr = PaddleOCR(
    lang=lang,
    ocr_version=ocr_version,
    use_doc_orientation_classify=False,
    use_doc_unwarping=False,
    use_textline_orientation=False,
)

img = np.full((120, 420, 3), 255, dtype=np.uint8)
cv2.putText(img, "Quick Translate Warmup", (8, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (20, 20, 20), 2, cv2.LINE_AA)

fd, path = tempfile.mkstemp(prefix="qt-paddle-warmup-", suffix=".png")
os.close(fd)
cv2.imwrite(path, img)

try:
    try:
        ocr.ocr(path, cls=False)
    except TypeError:
        ocr.ocr(path)
finally:
    try:
        os.remove(path)
    except OSError:
        pass

print("WARMUP_OK")
PY
else
  PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="$OCR_PADDLE_DISABLE_SOURCE_CHECK" \
    PADDLE_PDX_MODEL_SOURCE="$OCR_PADDLE_MODEL_SOURCE" \
    PADDLE_PDX_CACHE_HOME="$OCR_PADDLE_CACHE_HOME" \
    MODELSCOPE_CACHE="$OCR_MODEL_CACHE_DIR/modelscope" \
    HF_HOME="$OCR_MODEL_CACHE_DIR/hf" \
    XDG_CACHE_HOME="$OCR_MODEL_CACHE_DIR/xdg" \
    "$OCR_PYTHON" - "$OCR_PADDLE_LANG" "$OCR_PADDLE_OCR_VERSION" <<'PY'
import os
import sys
import tempfile

import cv2
import numpy as np
from paddleocr import PaddleOCR

lang = sys.argv[1]
ocr_version = sys.argv[2]

ocr = PaddleOCR(
    lang=lang,
    ocr_version=ocr_version,
    use_doc_orientation_classify=False,
    use_doc_unwarping=False,
    use_textline_orientation=False,
)

img = np.full((120, 420, 3), 255, dtype=np.uint8)
cv2.putText(img, "Quick Translate Warmup", (8, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (20, 20, 20), 2, cv2.LINE_AA)

fd, path = tempfile.mkstemp(prefix="qt-paddle-warmup-", suffix=".png")
os.close(fd)
cv2.imwrite(path, img)

try:
    try:
        ocr.ocr(path, cls=False)
    except TypeError:
        ocr.ocr(path)
finally:
    try:
        os.remove(path)
    except OSError:
        pass

print("WARMUP_OK")
PY
fi

echo "[quicktranslate] paddle warmup done"
