#!/bin/bash
# Manual microphone check. Run this from Terminal so macOS grants the same
# microphone permission Athena uses. It measures input levels. It does not
# need any audio clip from this repository.
set -euo pipefail

_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../lib/load-conf.sh
source "${_root}/lib/load-conf.sh"

py="${ATHENA_HOME}/venv/bin/python"
if [[ ! -x "${py}" ]]; then
  echo "The Python environment is missing. Run the Mac install script first." >&2
  exit 1
fi

echo "Speak normally to check microphone levels."
"${py}" "${ATHENA_HOME}/debug/miccheck.py" "${ATHENA_SECS:-10}"
