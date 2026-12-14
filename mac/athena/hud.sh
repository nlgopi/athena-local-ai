#!/usr/bin/env bash
# Turn the on-screen display on or off, or preview it.
#   hud.sh on
#   hud.sh off
#   hud.sh demo
set -euo pipefail

_here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib/load-conf.sh
source "${_here}/lib/load-conf.sh"

A="${ATHENA_HOME}"

case "${1:-}" in
  on)
    athena_set_key HUD on
    if ! pgrep -f "${A}/hud/hud.py" >/dev/null 2>&1; then
      mkdir -p "${A}/logs"
      nohup "${A}/venv/bin/python" "${A}/hud/hud.py" >>"${A}/logs/hud.log" 2>&1 &
    fi
    echo "Display is ON."
    ;;
  off)
    athena_set_key HUD off
    if pgrep -f "${A}/hud/hud.py" >/dev/null 2>&1; then
      pkill -f "${A}/hud/hud.py" || true
    fi
    echo "Display is OFF."
    ;;
  demo)
    if [[ ! -x "${A}/venv/bin/python" ]]; then
      echo "The display environment is missing. Run the Mac install script first." >&2
      exit 1
    fi
    "${A}/venv/bin/python" "${A}/hud/hud.py" --demo
    ;;
  *)
    sed -n '2,5p' "$0"
    exit 1
    ;;
esac
