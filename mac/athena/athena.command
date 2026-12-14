#!/bin/bash
# Opened by start.sh in a Terminal window. This window is Athena.
# Keep it open while you use her. You can type here, and answer yes or no.
set -euo pipefail

_here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib/load-conf.sh
source "${_here}/lib/load-conf.sh"

export PATH="${HOME}/.local/bin:${ATHENA_HOME}/bin:${PATH}"
export ATHENA_HUD=1
mkdir -p "${ATHENA_HOME}/run"
echo $$ > "${ATHENA_HOME}/run/hermes.pid"
cd "${ATHENA_HOME}"
printf '\033]0;Athena\007'
[[ -f "$HERMES_HOME/plugins/gx10_router/__init__.py" ]] || { echo "Missing Athena tool guard" >&2; exit 1; }
exec hermes --toolsets clarify
