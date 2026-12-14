#!/usr/bin/env bash
# Change or preview Athena's voice. The next reply uses the new voice.
#   voices.sh list
#   voices.sh preview <voice>
#   voices.sh set <voice> [speed]
#   voices.sh current
set -euo pipefail

_here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib/load-conf.sh
source "${_here}/lib/load-conf.sh"

A="${ATHENA_HOME}"
URL="http://${TTS_BIND}:${TTS_PORT}"

ensure_server() {
  if athena_http_ok "${URL}/health"; then
    return 0
  fi
  if [[ ! -x "${A}/venv/bin/python" ]]; then
    echo "The voice environment is missing. Run the Mac install script first." >&2
    exit 1
  fi
  echo "Starting Athena's voice server..."
  mkdir -p "${A}/logs"
  nohup "${A}/venv/bin/python" "${A}/kokoro_server.py" >>"${A}/logs/kokoro.log" 2>&1 &
  local _
  for _ in $(seq 1 60); do
    sleep 0.5
    if athena_http_ok "${URL}/health"; then
      return 0
    fi
  done
  echo "Voice server did not start. See ${A}/logs/kokoro.log" >&2
  exit 1
}

case "${1:-current}" in
  list)
    ensure_server
    curl -sf "${URL}/voices" | tr -d '[]" ' | tr ',' '\n' | while read -r v; do
      [[ -n "${v}" ]] || continue
      case "${v:0:2}" in
        af) d="American female" ;;
        am) d="American male" ;;
        bf) d="British female" ;;
        bm) d="British male" ;;
        *) d="other language" ;;
      esac
      if [[ "${v}" == "${VOICE}" ]]; then
        mark="*"
      else
        mark=" "
      fi
      printf '%s %-14s %s\n' "${mark}" "${v}" "${d}"
    done
    ;;
  preview)
    v="${2:-${VOICE}}"
    ensure_server
    text="${3:-Hello, I am Athena. This is how I sound with the ${v} voice.}"
    [[ "$v" =~ ^[A-Za-z0-9_]+$ ]] || exit 1
    tmp="$(mktemp)"
    if printf %s "${text}" | curl -sf --data-binary @- "${URL}/tts?voice=${v}&speed=${SPEED}" -o "${tmp}"; then
      afplay "${tmp}" || echo "Saved a preview but could not play it: ${tmp}"
    else
      echo "Could not preview '${v}'. Check the name with: voices.sh list"
    fi
    rm -f "${tmp}"
    ;;
  set)
    v="${2:-}"
    if [[ -z "${v}" ]]; then
      echo "Usage: voices.sh set <voice> [speed]" >&2
      exit 1
    fi
    if [[ ! "${v}" =~ ^[A-Za-z0-9_]+$ ]]; then
      echo "Voice names look like af_heart." >&2
      exit 1
    fi
    ensure_server
    if ! curl -sf "${URL}/voices" | tr -d '[]" ' | tr ',' '\n' | grep -Fx -- "${v}" >/dev/null; then
      echo "Unknown voice '${v}'. Run: voices.sh list" >&2
      exit 1
    fi
    athena_set_key VOICE "${v}"
    if [[ -n "${3:-}" ]]; then
      if [[ ! "${3}" =~ ^[0-9]+([.][0-9]+)?$ ]]; then
        echo "Speed should be a number such as 1.0 or 0.8." >&2
        exit 1
      fi
      athena_set_key SPEED "${3}"
    fi
    athena_reload_conf "${ATHENA_CONF}"
    echo "Athena's voice is now ${VOICE} (speed ${SPEED})."
    "$0" preview "${v}" "Voice changed. I am Athena, and this is my new voice."
    ;;
  current)
    echo "Voice: ${VOICE}   Speed: ${SPEED}   (settings file: ${ATHENA_CONF:-${A}/athena.conf})"
    ;;
  *)
    sed -n '2,6p' "$0"
    ;;
esac
