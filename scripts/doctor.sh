#!/usr/bin/env bash
# Check Athena: settings, models, services, and the cable from the Mac to the GX10.
# Exit 0 when the important checks pass. Exit 1 when something needs attention.
set -euo pipefail

_here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
conf_lib=""
if [[ -f "${_here}/lib/load-conf.sh" ]]; then
  conf_lib="${_here}/lib/load-conf.sh"
elif [[ -f "${_here}/../mac/athena/lib/load-conf.sh" ]]; then
  conf_lib="${_here}/../mac/athena/lib/load-conf.sh"
else
  echo "Cannot find Athena's settings loader." >&2
  exit 1
fi
# shellcheck source=../mac/athena/lib/load-conf.sh
source "${conf_lib}"

ok() { printf '  ok    %s\n' "$*"; }
note() { printf '  ..    %s\n' "$*"; }
bad() { printf '  FAIL  %s\n' "$*"; problems=$((problems + 1)); }

problems=0

usage() {
  cat <<'EOF'
Check Athena from the machine you are on.

  bash scripts/doctor.sh

On the Mac it checks Ollama, the models, the voice, Hermes, and the cable
to the GX10. On the GX10 it checks Ollama, the models, and the cable link.
Open WebUI is reported but is not required.
EOF
}

model_present() {
  local name="$1"
  command -v ollama >/dev/null 2>&1 || return 1
  ollama list 2>/dev/null | awk 'NR>1 { print $1 }' | grep -Fx -- "${name}" >/dev/null
}

check_model() {
  local name="$1"
  if model_present "${name}"; then
    ok "Model ${name} is installed"
  else
    bad "Model ${name} is not installed. The install script downloads it."
  fi
}

service_active() {
  systemctl --user is-active --quiet "$1" >/dev/null 2>&1 || return 1
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

echo "Athena doctor"
if [[ "${ATHENA_CONF_IS_EXAMPLE}" == "1" ]]; then
  echo "Using the example settings (install has not created athena.conf yet):"
else
  echo "Using settings:"
fi
echo "  ${ATHENA_CONF:-"(built-in defaults)"}"
echo ""

role="$(uname -s)"
case "${role}" in
  Darwin) echo "This looks like the Mac mini." ;;
  Linux) echo "This is Linux, so the GX10 checks are used." ;;
  *) echo "This system is ${role}. Checks that do not apply are skipped." ;;
esac
echo ""

if ! command -v ollama >/dev/null 2>&1; then
  bad "Ollama is not installed."
else
  ok "Ollama program is installed ($(ollama --version 2>/dev/null || echo unknown version))"
  if athena_http_ok "http://${OLLAMA_BIND}:${OLLAMA_PORT}/api/version"; then
    ok "Ollama is answering on ${OLLAMA_BIND}:${OLLAMA_PORT}"
  else
    bad "Ollama is installed but not answering on ${OLLAMA_BIND}:${OLLAMA_PORT}."
  fi
fi

if [[ "${role}" == "Darwin" ]]; then
  if command -v ollama >/dev/null 2>&1; then
    check_model "${JUDGE_MODEL}"
    if [[ "${MAC_MODEL}" != "${JUDGE_MODEL}" ]]; then
      check_model "${MAC_MODEL}"
    fi
  fi
  if athena_http_ok "http://${TTS_BIND}:${TTS_PORT}/health"; then
    ok "Voice server is running on ${TTS_BIND}:${TTS_PORT}"
  else
    bad "Voice server is not running. Start Athena with: ${ATHENA_HOME}/start.sh"
  fi
  if [[ -f "${ATHENA_HOME}/run/hermes.pid" ]] && kill -0 "$(cat "${ATHENA_HOME}/run/hermes.pid")" 2>/dev/null; then
    ok "Hermes is running"
  elif pgrep -f "hermes_cli.main" >/dev/null 2>&1; then
    ok "Hermes is running"
  else
    bad "Hermes is not running. Start Athena with: ${ATHENA_HOME}/start.sh"
  fi
  if [[ "${HUD}" == "on" ]]; then
    if pgrep -f "${ATHENA_HOME}/hud/hud.py" >/dev/null 2>&1; then
      ok "On-screen display is running"
    else
      note "On-screen display is not running. start.sh starts it when HUD=on."
    fi
  else
    note "On-screen display is turned off in settings (HUD=off)."
  fi
  if [[ "${WEB_VOICE}" == "on" ]]; then
    if [[ ! -d "/Applications/Google Chrome.app" ]]; then
      bad "Voice browsing is on, but Google Chrome is not in the Applications folder."
    elif ! "${ATHENA_HOME}/browser/env/bin/python" -c 'import playwright, certifi' >/dev/null 2>&1; then
      bad "Voice browsing is on, but its libraries are missing. Run: bash scripts/install-mac.sh"
    elif pgrep -f "${ATHENA_HOME}/browser/runner.py" >/dev/null 2>&1; then
      ok "Voice browsing is on and its helper is running"
    else
      note "Voice browsing is on. Its helper starts with start.sh."
    fi
  else
    note "Voice browsing is turned off in settings (WEB_VOICE=off)."
  fi
  echo ""
  echo "Cable to the GX10"
  if athena_mac_only; then
    note "Mac-only mode is on (MAC_ONLY=${MAC_ONLY}, GX10=${GX10}). The GX10 is not checked."
    note "See docs/mac-only-mode.md if that is not what you wanted."
  elif athena_http_ok "http://${GX10_HOST}:${GX10_PORT}/api/version"; then
    ok "The Mac can reach Ollama on the GX10 at ${GX10_HOST}:${GX10_PORT}"
  else
    bad "The Mac cannot reach ${GX10_HOST} port ${GX10_PORT}."
    note "Check the cable, the two addresses in athena.conf, and on the GX10 run: bash scripts/install-gx10.sh"
  fi
elif [[ "${role}" == "Linux" ]]; then
  if command -v ollama >/dev/null 2>&1; then
    check_model "${GX10_MODEL}"
    if [[ "${GX10_CODER_MODEL}" != "${GX10_MODEL}" ]]; then
      check_model "${GX10_CODER_MODEL}"
    fi
  fi
  echo ""
  echo "Cable link"
  if command -v systemctl >/dev/null 2>&1 && service_active athena-ollama-link; then
    ok "Cable link service athena-ollama-link is running"
  else
    bad "Cable link service is not running. On the GX10 run: bash scripts/install-gx10.sh"
  fi
  if athena_http_ok "http://${GX10_CABLE_IP}:${OLLAMA_PORT}/api/version"; then
    ok "Ollama answers on the cable address ${GX10_CABLE_IP}:${OLLAMA_PORT}"
  else
    bad "Nothing is answering on the cable address ${GX10_CABLE_IP}:${OLLAMA_PORT}."
  fi
  echo ""
  echo "Optional web page"
  if athena_http_ok "http://${OPEN_WEBUI_BIND}:${OPEN_WEBUI_PORT}/"; then
    ok "Open WebUI is answering on ${OPEN_WEBUI_BIND}:${OPEN_WEBUI_PORT} (optional)"
  else
    note "Open WebUI is not running. Athena does not need it."
  fi
  if [[ "${GX10_PARALLEL}" != "${OLLAMA_NUM_PARALLEL}" ]]; then
    note "GX10_PARALLEL is ${GX10_PARALLEL} and OLLAMA_NUM_PARALLEL is ${OLLAMA_NUM_PARALLEL}. Time estimates are better when these match."
  else
    note "Parallel setting in athena.conf is ${GX10_PARALLEL}. The GX10's system Ollama uses its own service setting, which is 1 until you change it."
  fi
fi

echo ""
if [[ "${problems}" -eq 0 ]]; then
  echo "All important checks passed."
  exit 0
fi
echo "${problems} check(s) need attention."
exit 1
