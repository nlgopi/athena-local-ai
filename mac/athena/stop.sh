#!/usr/bin/env bash
# Stop Athena: Hermes, the display, the voice, and the local model server.
# stop.sh --keep-model leaves Ollama running.
set -euo pipefail

_here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib/load-conf.sh
source "${_here}/lib/load-conf.sh"

A="${ATHENA_HOME}"
keep_model=0
if [[ "${1:-}" == "--keep-model" ]]; then
  keep_model=1
fi

pids=()

add_pid() {
  local p="$1"
  local existing
  [[ "${p}" =~ ^[0-9]+$ ]] || return 0
  if [[ "${p}" -le 1 || "${p}" -eq $$ || "${p}" -eq "${PPID}" ]]; then
    return 0
  fi
  if [[ ${#pids[@]} -gt 0 ]]; then
    for existing in "${pids[@]}"; do
      [[ "${existing}" == "${p}" ]] && return 0
    done
  fi
  pids+=("${p}")
}

walk() {
  local parent="$1"
  local child
  [[ "${parent}" =~ ^[1-9][0-9]*$ ]] || return 0
  while IFS= read -r child; do
    [[ -n "${child}" ]] || continue
    walk "${child}"
  done < <(pgrep -P "${parent}" || true)
  add_pid "${parent}"
}

add_matches() {
  local pattern="$1"
  local p
  while IFS= read -r p; do
    add_pid "${p}"
  done < <(pgrep -f "${pattern}" || true)
}

if [[ -f "${A}/run/hermes.pid" ]]; then
  pid="$(cat "${A}/run/hermes.pid")"
  if [[ "$pid" =~ ^[1-9][0-9]+$ ]] && [[ "$(ps -p "$pid" -o command=)" == *hermes*"--toolsets clarify"* ]]; then
    walk "$pid"
  fi
fi

add_matches "${A}/hud/hud.py"
add_matches "${A}/kokoro_server.py"
add_matches "${A}/browser/runner.py"
add_matches "${A}/browser/live_browser.py"
if [[ "${keep_model}" -eq 0 ]]; then
  add_matches "${A}/bin/ollama serve"

fi

if [[ ${#pids[@]} -gt 0 ]]; then
  kill -INT "${pids[@]}" 2>/dev/null || true
fi

alive=()
for _ in 1 2 3 4 5 6; do
  alive=()
  if [[ ${#pids[@]} -eq 0 ]]; then
    break
  fi
  for p in "${pids[@]}"; do
    if kill -0 "${p}" 2>/dev/null; then
      alive+=("${p}")
    fi
  done
  if [[ ${#alive[@]} -eq 0 ]]; then
    break
  fi
  sleep 1
done

if [[ ${#alive[@]} -gt 0 ]]; then
  kill -TERM "${alive[@]}" 2>/dev/null || true
  sleep 2
  for p in "${alive[@]}"; do
    if kill -0 "${p}" 2>/dev/null; then
      kill -9 "${p}" 2>/dev/null || true
    fi
  done
fi

rm -f "${A}/run/hermes.pid"
mkdir -p "${A}/run"
printf '%s\n' '{"state": "idle", "ts": 0, "pid": 0}' > "${A}/run/state.json"
rm -f "${A}/run/dismiss"
rm -rf "${A}/run/controls"
sleep 1

left=""
if [[ ${#pids[@]} -gt 0 ]]; then
  for p in "${pids[@]}"; do
    if kill -0 "${p}" 2>/dev/null; then
      left="${left}$(ps -o pid=,command= -p "${p}" | cut -c1-100)"$'\n'
    fi
  done
fi

if [[ -n "${left}" ]]; then
  echo "Athena stopped, but these are still running:"
  printf '%s' "${left}"
else
  echo "Athena stopped (nothing left running)."
fi
