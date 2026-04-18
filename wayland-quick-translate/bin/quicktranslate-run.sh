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

SOURCE_LANG="${SOURCE_LANG:-en}"
TARGET_LANG="${TARGET_LANG:-zh-CN}"
API_URL="${API_URL:-https://api.mymemory.translated.net/get}"
MYMEMORY_TIMEOUT_SECONDS="${MYMEMORY_TIMEOUT_SECONDS:-15}"
TRANSLATION_PROVIDER="${TRANSLATION_PROVIDER:-auto}"

DEEPSEEK_API_KEY="${DEEPSEEK_API_KEY:-}"
DEEPSEEK_BASE_URL="${DEEPSEEK_BASE_URL:-https://api.deepseek.com/v1/chat/completions}"
DEEPSEEK_MODEL="${DEEPSEEK_MODEL:-deepseek-chat}"
DEEPSEEK_TIMEOUT_SECONDS="${DEEPSEEK_TIMEOUT_SECONDS:-30}"
STATE_FILE="${STATE_FILE:-/tmp/quicktranslate-last-selection.txt}"
FORCED_TEXT=""
FORCED_TEXT_FILE=""
BYPASS_STALE_CHECK=0
TRANSLATE_ONLY=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --text)
      FORCED_TEXT="${2:-}"
      shift 2
      ;;
    --text-file)
      FORCED_TEXT_FILE="${2:-}"
      shift 2
      ;;
    --skip-stale-check)
      BYPASS_STALE_CHECK=1
      shift
      ;;
    --translate-only)
      TRANSLATE_ONLY=1
      shift
      ;;
    *)
      shift
      ;;
  esac
done

notify() {
  notify-send "Quick Translate" "$1"
}

show_window() {
  local source="$1"
  local translated="$2"
  local gui_script="$SCRIPT_DIR/quicktranslate-window.py"

  if [[ ! -x "$gui_script" ]]; then
    return 1
  fi

  local source_b64 translated_b64
  source_b64="$(printf '%s' "$source" | base64 -w0)"
  translated_b64="$(printf '%s' "$translated" | base64 -w0)"

  nohup python3 "$gui_script" \
    --source-b64 "$source_b64" \
    --translated-b64 "$translated_b64" >/dev/null 2>&1 &

  return 0
}

translate_with_deepseek() {
  local text="$1"
  local payload response

  if [[ -z "${DEEPSEEK_API_KEY//[[:space:]]/}" ]]; then
    return 1
  fi

  payload="$(python3 - <<'PY' "$text" "$SOURCE_LANG" "$TARGET_LANG" "$DEEPSEEK_MODEL"
import json, sys
text, source_lang, target_lang, model = sys.argv[1:5]
system_prompt = (
    "You are a professional translation engine. "
    "Translate accurately and naturally. "
    "Output only the translated text with no explanations. "
    "Keep code identifiers, CLI flags, file paths, URLs, and variable names unchanged. "
    "If OCR input contains obvious garbled symbols, ignore them and translate only meaningful text. "
    "For normal prose, do not leave English words untranslated."
)
user_prompt = f"Translate from {source_lang} to {target_lang}:\n\n{text}"
print(json.dumps({
    "model": model,
    "temperature": 0.1,
    "messages": [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ]
}, ensure_ascii=False))
PY
)"

  response="$(curl -fsS \
    --max-time "$DEEPSEEK_TIMEOUT_SECONDS" \
    -H "Content-Type: application/json" \
    -H "Authorization: Bearer ${DEEPSEEK_API_KEY}" \
    -d "$payload" \
    "$DEEPSEEK_BASE_URL" 2>/dev/null || true)"

  if [[ -z "${response//[[:space:]]/}" ]]; then
    return 1
  fi

  python3 -c '
import json, sys
raw = sys.argv[1]
try:
    data = json.loads(raw)
except Exception:
    print("")
    raise SystemExit(0)
content = ""
choices = data.get("choices") or []
if choices and isinstance(choices[0], dict):
    msg = choices[0].get("message") or {}
    content = msg.get("content") or ""
print(content.strip())
' "$response"
}

translate_with_mymemory() {
  local text="$1"
  local response
  response="$(curl -fsS --get \
    --max-time "$MYMEMORY_TIMEOUT_SECONDS" \
    --data-urlencode "q=${text}" \
    --data-urlencode "langpair=${SOURCE_LANG}|${TARGET_LANG}" \
    "${API_URL}" 2>/dev/null || true)"

  if [[ -z "${response//[[:space:]]/}" ]]; then
    return 1
  fi

  python3 -c '
import json, sys
raw = sys.argv[1]
try:
    d = json.loads(raw)
except Exception:
    print("")
    raise SystemExit(0)
print((d.get("responseData", {}) or {}).get("translatedText", "").strip())
' "$response"
}

read_primary_text() {
  local text=""

  if command -v wl-paste >/dev/null 2>&1; then
    text="$(wl-paste --primary --no-newline 2>/dev/null || true)"
    printf '%s' "$text"
    return 0
  fi

  if command -v xclip >/dev/null 2>&1; then
    text="$(xclip -o -selection primary 2>/dev/null || true)"
    printf '%s' "$text"
    return 0
  fi

  if command -v xsel >/dev/null 2>&1; then
    text="$(xsel -o -p 2>/dev/null || true)"
    printf '%s' "$text"
    return 0
  fi

  printf ''
  return 0
}

read_clipboard_text() {
  local text=""

  if command -v wl-paste >/dev/null 2>&1; then
    text="$(wl-paste --no-newline 2>/dev/null || true)"
    printf '%s' "$text"
    return 0
  fi

  if command -v xclip >/dev/null 2>&1; then
    text="$(xclip -o -selection clipboard 2>/dev/null || true)"
    printf '%s' "$text"
    return 0
  fi

  if command -v xsel >/dev/null 2>&1; then
    text="$(xsel -o -b 2>/dev/null || true)"
    printf '%s' "$text"
    return 0
  fi

  printf ''
  return 0
}

get_text() {
  local primary clipboard last_text
  primary="$(read_primary_text)"
  clipboard="$(read_clipboard_text)"
  last_text=""
  if [[ -f "$STATE_FILE" ]]; then
    last_text="$(cat "$STATE_FILE" 2>/dev/null || true)"
  fi

  if [[ -n "${primary//[[:space:]]/}" ]]; then
    if [[ "$primary" == "$last_text" && -n "${clipboard//[[:space:]]/}" && "$clipboard" != "$last_text" ]]; then
      printf 'clipboard\t%s' "$clipboard"
      return 0
    fi
    printf 'primary\t%s' "$primary"
    return 0
  fi

  if [[ -n "${clipboard//[[:space:]]/}" ]]; then
    printf 'clipboard\t%s' "$clipboard"
    return 0
  fi

  printf 'none\t'
  return 0
}

if [[ -n "${FORCED_TEXT_FILE}" && -f "${FORCED_TEXT_FILE}" ]]; then
  SELECTED_TEXT="$(cat "$FORCED_TEXT_FILE" 2>/dev/null || true)"
  SELECTED_SOURCE="file"
elif [[ -n "${FORCED_TEXT}" ]]; then
  SELECTED_TEXT="$FORCED_TEXT"
  SELECTED_SOURCE="arg"
else
  TEXT_RESULT="$(get_text)"
  SELECTED_SOURCE="${TEXT_RESULT%%$'\t'*}"
  SELECTED_TEXT="${TEXT_RESULT#*$'\t'}"
fi
SELECTED_TEXT="${SELECTED_TEXT//$'\r'/}"

if [[ -z "${SELECTED_TEXT//[[:space:]]/}" ]]; then
  notify "No selected text detected."
  exit 0
fi

LAST_TEXT=""
if [[ -f "$STATE_FILE" ]]; then
  LAST_TEXT="$(cat "$STATE_FILE" 2>/dev/null || true)"
fi
if [[ "$BYPASS_STALE_CHECK" -eq 0 && "$SELECTED_TEXT" == "$LAST_TEXT" ]]; then
  notify "Selection seems unchanged. Some apps (like WeChat on Wayland) may not expose new selection. Try Ctrl+C then Alt+z."
  exit 0
fi

PROVIDER_EFFECTIVE="$TRANSLATION_PROVIDER"
if [[ "$PROVIDER_EFFECTIVE" == "auto" ]]; then
  if [[ -n "${DEEPSEEK_API_KEY//[[:space:]]/}" ]]; then
    PROVIDER_EFFECTIVE="deepseek"
  else
    PROVIDER_EFFECTIVE="mymemory"
  fi
fi

TRANSLATED=""
if [[ "$PROVIDER_EFFECTIVE" == "deepseek" ]]; then
  TRANSLATED="$(translate_with_deepseek "$SELECTED_TEXT")"
  if [[ -z "${TRANSLATED//[[:space:]]/}" ]]; then
    notify "DeepSeek translation failed, fallback to MyMemory."
    TRANSLATED="$(translate_with_mymemory "$SELECTED_TEXT")"
  fi
else
  TRANSLATED="$(translate_with_mymemory "$SELECTED_TEXT")"
fi

if [[ -z "${TRANSLATED//[[:space:]]/}" ]]; then
  notify "Translation failed or empty result."
  exit 1
fi

if [[ "$TRANSLATE_ONLY" -eq 1 ]]; then
  printf '%s\n' "$TRANSLATED"
  exit 0
fi

printf '%s' "$SELECTED_TEXT" >"$STATE_FILE" 2>/dev/null || true

if ! show_window "$SELECTED_TEXT" "$TRANSLATED"; then
  notify "${SELECTED_TEXT}\n→\n${TRANSLATED}"
fi
