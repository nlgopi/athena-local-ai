#!/usr/bin/env bash
# Start Athena: the local model, the voice, the optional on-screen display, and Hermes.
# Safe to run more than once. It leaves anything that is already running.
set -euo pipefail

_here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib/load-conf.sh
source "${_here}/lib/load-conf.sh"

A="${ATHENA_HOME}"
export PATH="${HOME}/.local/bin:${A}/bin:${PATH}"
mkdir -p "${A}/run" "${A}/logs"

ollama_url="http://${OLLAMA_BIND}:${OLLAMA_PORT}/api/version"
voice_url="http://${TTS_BIND}:${TTS_PORT}/health"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "start.sh is for the Mac mini. On the GX10 the model server is started by Linux itself." >&2
  exit 1
fi

# One Athena at a time. If she is not already up, clear leftovers but keep Ollama if it is up.
if [[ ! -f "${A}/run/hermes.pid" ]] || ! kill -0 "$(cat "${A}/run/hermes.pid")" 2>/dev/null; then
  "${A}/stop.sh" --keep-model >/dev/null 2>&1 || true
fi

if ! "${A}/mic-check.sh"; then
  echo "(Athena will start, but she cannot hear you until a microphone is connected.)"
fi

if ! athena_http_ok "${ollama_url}"; then
  if [[ -x "${A}/bin/ollama" ]]; then
    ollama_bin="${A}/bin/ollama"
  elif command -v ollama >/dev/null 2>&1; then
    ollama_bin="$(command -v ollama)"
  else
    echo "Ollama is not installed. On the Mac, run: bash scripts/install-mac.sh" >&2
    exit 1
  fi
  echo "Starting the local model server (Ollama)..."
  # These settings apply only to the Ollama process Athena starts.
  env \
    OLLAMA_HOST="${OLLAMA_BIND}:${OLLAMA_PORT}" \
    OLLAMA_CONTEXT_LENGTH="${OLLAMA_CONTEXT_LENGTH}" \
    OLLAMA_KEEP_ALIVE="${OLLAMA_KEEP_ALIVE}" \
    OLLAMA_NUM_PARALLEL="${OLLAMA_NUM_PARALLEL}" \
    OLLAMA_MAX_LOADED_MODELS="${OLLAMA_MAX_LOADED_MODELS}" \
    nohup "${A}/bin/detach" "${ollama_bin}" serve >>"${A}/logs/ollama.log" 2>&1 &
  ready=0
  for _ in $(seq 1 40); do
    sleep 0.5
    if athena_http_ok "${ollama_url}"; then
      ready=1
      break
    fi
  done
  if [[ "${ready}" -ne 1 ]]; then
    echo "Ollama did not start. See ${A}/logs/ollama.log" >&2
    exit 1
  fi
else
  echo "Ollama is already running. Parallel settings in athena.conf apply only when Athena starts Ollama herself."
fi

if ! athena_http_ok "${voice_url}"; then
  echo "Starting Athena's voice (Kokoro)..."
  if [[ ! -x "${A}/venv/bin/python" ]]; then
    echo "The voice environment is missing. Run: bash scripts/install-mac.sh" >&2
    exit 1
  fi
  nohup "${A}/bin/detach" "${A}/venv/bin/python" "${A}/kokoro_server.py" >>"${A}/logs/kokoro.log" 2>&1 &
fi

if [[ "${HUD}" == "on" ]] && ! pgrep -f "${A}/hud/hud.py" >/dev/null 2>&1; then
  echo "Starting the on-screen display..."
  nohup "${A}/bin/detach" "${A}/venv/bin/python" "${A}/hud/hud.py" >>"${A}/logs/hud.log" 2>&1 &
fi

if [[ "${WEB_VOICE}" == "on" ]] && ! pgrep -f "${A}/browser/runner.py" >/dev/null 2>&1; then
  if [[ -x "${A}/browser/env/bin/python" ]]; then
    echo "Starting the voice browser helper (Chrome opens only when you ask for a page)..."
    ATHENA_HOME="${A}" nohup "${A}/bin/detach" "${A}/browser/env/bin/python" -E -s -B "${A}/browser/runner.py" >/dev/null 2>&1 &
  else
    echo "WEB_VOICE=on, but the browser environment is missing. Run: bash scripts/install-mac.sh"
  fi
fi

# Load the Mac's main model now so the first answer is quicker.
if [[ "${MAC_MODEL}" =~ ^[A-Za-z0-9._:-]+$ ]]; then
  curl -s --max-time 120 "http://${OLLAMA_BIND}:${OLLAMA_PORT}/api/generate" \
    -d "{\"model\":\"${MAC_MODEL}\",\"prompt\":\"\",\"keep_alive\":${OLLAMA_KEEP_ALIVE}}" \
    >/dev/null 2>&1 &
fi

if [[ -f "${A}/run/hermes.pid" ]] && kill -0 "$(cat "${A}/run/hermes.pid")" 2>/dev/null; then
  echo "Athena is already running (Terminal window)."
else
  echo "Opening Athena in Terminal..."
  open -a Terminal "${A}/athena.command"
fi

echo "Athena is starting. Say \"Hey Athena\" once a microphone is connected."
