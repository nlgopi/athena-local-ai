#!/usr/bin/env bash
# Shared settings loader. Other scripts source this file. Do not run it alone.
# Defaults match athena.conf.example. A real athena.conf overrides them.

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
  echo "Source this file from another script. Do not run it directly." >&2
  exit 1
fi

# Defaults. Keep these in step with athena.conf.example.
ATHENA_HOME="${ATHENA_HOME:-${HOME}/athena-clean}"
MAC_HOST="${MAC_HOST:-mac-mini.local}"
GX10_HOST="${GX10_HOST:-192.168.246.2}"
GX10_PORT="${GX10_PORT:-11434}"
MAC_CABLE_IP="${MAC_CABLE_IP:-192.168.246.1}"
GX10_CABLE_IP="${GX10_CABLE_IP:-192.168.246.2}"
CABLE_SUBNET="${CABLE_SUBNET:-192.168.246.0/24}"
CABLE_PREFIX="${CABLE_PREFIX:-24}"
OLLAMA_PORT="${OLLAMA_PORT:-11434}"
OLLAMA_BIND="${OLLAMA_BIND:-127.0.0.1}"
TTS_PORT="${TTS_PORT:-8880}"
TTS_BIND="${TTS_BIND:-127.0.0.1}"
OPEN_WEBUI_PORT="${OPEN_WEBUI_PORT:-8080}"
OPEN_WEBUI_BIND="${OPEN_WEBUI_BIND:-127.0.0.1}"
MAC_MODEL="${MAC_MODEL:-qwen3.6:35b-a3b}"
JUDGE_MODEL="${JUDGE_MODEL:-qwen3.5:4b-q8_0}"
GX10_MODEL="${GX10_MODEL:-qwen3.6:35b-a3b}"
GX10_CODER_MODEL="${GX10_CODER_MODEL:-qwen3-coder:30b}"
OLLAMA_CONTEXT_LENGTH="${OLLAMA_CONTEXT_LENGTH:-65536}"
OLLAMA_KEEP_ALIVE="${OLLAMA_KEEP_ALIVE:--1}"
OLLAMA_NUM_PARALLEL="${OLLAMA_NUM_PARALLEL:-1}"
OLLAMA_MAX_LOADED_MODELS="${OLLAMA_MAX_LOADED_MODELS:-2}"
VOICE="${VOICE:-af_heart}"
SPEED="${SPEED:-1.0}"
WAKE_WORD="${WAKE_WORD:-hey athena}"
MAC_ONLY="${MAC_ONLY:-off}"
GX10="${GX10:-on}"
ROUTER="${ROUTER:-model}"
BACKGROUND="${BACKGROUND:-off}"
MAX_JOBS="${MAX_JOBS:-3}"
GX10_PARALLEL="${GX10_PARALLEL:-1}"
ASK_AFTER_READY="${ASK_AFTER_READY:-on}"
HUD="${HUD:-on}"
SPEAK_REPLIES="${SPEAK_REPLIES:-on}"
WEB_VOICE="${WEB_VOICE:-off}"
LAUNCHD_LABEL="${LAUNCHD_LABEL:-com.example.athenaclean}"
export SAVE_RESULTS=off
umask 077
export HERMES_HOME="${ATHENA_HOME}/hermes"
KOKORO_MODEL_URL="${KOKORO_MODEL_URL:-https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx}"
KOKORO_VOICES_URL="${KOKORO_VOICES_URL:-https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin}"
ATHENA_CONF="${ATHENA_CONF:-}"
ATHENA_CONF_IS_EXAMPLE="${ATHENA_CONF_IS_EXAMPLE:-0}"

athena_find_conf() {
  local candidates=()
  local c lib_dir root
  if [[ -n "${ATHENA_CONF}" && -f "${ATHENA_CONF}" ]]; then
    candidates+=("${ATHENA_CONF}")
  fi
  candidates+=(
    "${ATHENA_HOME}/athena.conf"
    "${HOME}/athena-clean/athena.conf"
  )
  lib_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  root="$(cd "${lib_dir}/../../.." && pwd)"
  candidates+=("${root}/athena.conf" "${root}/athena.conf.example")
  for c in "${candidates[@]}"; do
    if [[ -f "${c}" && "${c}" != *.example ]]; then
      printf '%s\n' "${c}"
      return 0
    fi
  done
  for c in "${candidates[@]}"; do
    if [[ -f "${c}" ]]; then
      printf '%s\n' "${c}"
      return 0
    fi
  done
  return 1
}

athena_reload_conf() {
  local file="${1:-}"
  local line key value seen=" "
  [[ -f "$file" && ! -L "$file" ]] || return 1
  while IFS= read -r line || [[ -n "$line" ]]; do
    case "$line" in ""|"#"*) continue ;; esac
    [[ "$line" == *=* ]] || return 1
    key="${line%%=*}"
    value="${line#*=}"
    case "$key" in
      MAC_HOST|GX10_HOST|GX10_PORT|MAC_CABLE_IP|GX10_CABLE_IP|CABLE_SUBNET|CABLE_PREFIX|OLLAMA_PORT|OLLAMA_BIND|TTS_PORT|TTS_BIND|OPEN_WEBUI_PORT|OPEN_WEBUI_BIND|MAC_MODEL|JUDGE_MODEL|GX10_MODEL|GX10_CODER_MODEL|OLLAMA_CONTEXT_LENGTH|OLLAMA_KEEP_ALIVE|OLLAMA_NUM_PARALLEL|OLLAMA_MAX_LOADED_MODELS|VOICE|SPEED|WAKE_WORD|MAC_ONLY|GX10|ROUTER|BACKGROUND|MAX_JOBS|GX10_PARALLEL|ASK_AFTER_READY|HUD|SPEAK_REPLIES|LAUNCHD_LABEL|SAVE_RESULTS|WEB_VOICE) ;;
      *) echo "Unknown Athena setting" >&2; return 1 ;;
    esac
    [[ "$seen" != *" $key "* ]] || return 1
    seen="$seen$key "
    case "$key" in
      WAKE_WORD)
        value="${value#\"}"
        value="${value%\"}"
        [[ "$value" =~ ^[a-zA-Z][a-zA-Z[:space:]]*$ ]] || return 1 ;;
      LAUNCHD_LABEL) [[ "$value" == com.example.athenaclean ]] || return 1 ;;
      *_BIND) [[ "$value" == 127.0.0.1 ]] || return 1 ;;
      *_PORT) [[ "$value" =~ ^[1-9][0-9]{0,4}$ && "$value" -le 65535 ]] || return 1 ;;
      MAC_CABLE_IP|GX10_CABLE_IP|GX10_HOST|CABLE_SUBNET)
        [[ "$value" =~ ^(10[.]|192[.]168[.]|172[.](1[6-9]|2[0-9]|3[01])[.])[0-9.]+(/[0-9]+)?$ ]] || return 1
        if [[ "$key" == CABLE_SUBNET ]]; then
          [[ "$value" == */24 ]] || return 1
        else
          [[ "$value" != */* ]] || return 1
          [[ "$value" =~ ^([0-9]{1,3}[.]){3}[0-9]{1,3}$ ]] || return 1
        fi ;;
      MAC_ONLY|GX10|BACKGROUND|SAVE_RESULTS|ASK_AFTER_READY|HUD|SPEAK_REPLIES|WEB_VOICE)
        [[ "$value" == on || "$value" == off ]] || return 1 ;;
      *) [[ "$value" =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.:-]*$ || "$value" == -1 ]] || return 1 ;;
    esac
    printf -v "$key" %s "$value"
    export "${key?}"
  done < "$file"
  [[ "$GX10_HOST" == "$GX10_CABLE_IP" && "$GX10_CABLE_IP" != "$MAC_CABLE_IP" ]] || return 1
  ATHENA_CONF="${file}"
  case "${file}" in
    *.example) ATHENA_CONF_IS_EXAMPLE=1 ;;
    *) ATHENA_CONF_IS_EXAMPLE=0 ;;
  esac
}

# True when new work should stay on the Mac.
athena_mac_only() {
  case "${MAC_ONLY}" in
    on|1|yes|true|ON|YES|TRUE) return 0 ;;
  esac
  case "${GX10}" in
    off|0|no|false|OFF|NO|FALSE) return 0 ;;
  esac
  return 1
}

athena_http_ok() {
  curl -sf --max-time 3 "$1" >/dev/null 2>&1
}

# Change one key in the real athena.conf. Refuses the example file.
athena_set_key() {
  local key="$1"
  local value="$2"
  local file tmp
  file="${ATHENA_CONF:-${ATHENA_HOME}/athena.conf}"
  if [[ ! -f "${file}" || "${file}" == *.example ]]; then
    echo "Refusing to edit ${file}. Install Athena first so athena.conf exists." >&2
    return 1
  fi
  if [[ ! "${key}" =~ ^[A-Z0-9_]+$ ]]; then
    echo "Bad settings name: ${key}" >&2
    return 1
  fi
  tmp="$(mktemp "${file}.tmp.XXXXXX")"
  if grep -qE "^${key}=" "${file}"; then
    awk -v k="${key}" -v v="${value}" 'BEGIN { FS = OFS = "=" } $1 == k { print k "=" v; next } { print }' "${file}" > "${tmp}"
  else
    cat "${file}" > "${tmp}"
    printf '%s=%s\n' "${key}" "${value}" >> "${tmp}"
  fi
  mv "${tmp}" "${file}"
  ATHENA_CONF="${file}"
  athena_reload_conf "${file}"
}

# Load a settings file when one already exists. A missing file is fine:
# the defaults above stay in place until an install script creates athena.conf.
_athena_found="$(athena_find_conf || true)"
if [[ -n "${_athena_found}" ]]; then
  athena_reload_conf "${_athena_found}" || { echo "Invalid Athena settings" >&2; exit 1; }
fi
unset _athena_found
