#!/usr/bin/env bash
# Start Athena when you log in to the Mac, or stop doing that.
#   autostart.sh on
#   autostart.sh off
set -euo pipefail

_here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib/load-conf.sh
source "${_here}/lib/load-conf.sh"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "autostart.sh is for the Mac mini." >&2
  exit 1
fi

if [[ ! "${LAUNCHD_LABEL}" =~ ^[A-Za-z0-9._-]+$ ]]; then
  echo "LAUNCHD_LABEL should contain only letters, numbers, dots, and dashes." >&2
  exit 1
fi

agents="${HOME}/Library/LaunchAgents"
plist="${agents}/${LAUNCHD_LABEL}.plist"
uid="$(id -u)"

write_plist() {
  mkdir -p "${agents}" "${ATHENA_HOME}/logs"
  python3 - "${plist}" "${LAUNCHD_LABEL}" "${ATHENA_HOME}" <<'PY'
import pathlib, sys
dest, label, athena = sys.argv[1:]
text = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>LABEL</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>ATHENA/start.sh</string></array>
<key>RunAtLoad</key><true/>
<key>StandardOutPath</key><string>ATHENA/logs/autostart.log</string>
<key>StandardErrorPath</key><string>ATHENA/logs/autostart.log</string>
</dict></plist>
"""
text = text.replace("LABEL", label).replace("ATHENA", athena)
pathlib.Path(dest).write_text(text)
PY
  chmod 644 "${plist}"
}

case "${1:-}" in
  on)
    write_plist
    if launchctl print "gui/${uid}/${LAUNCHD_LABEL}" >/dev/null 2>&1; then
      echo "Athena will already start when you log in."
    elif launchctl bootstrap "gui/${uid}" "${plist}" 2>/dev/null; then
      echo "Athena will start automatically at login."
    elif launchctl load "${plist}" 2>/dev/null; then
      echo "Athena will start automatically at login."
    else
      echo "Could not load the login helper. Start Athena yourself with: ${ATHENA_HOME}/start.sh" >&2
      exit 1
    fi
    ;;
  off)
    launchctl bootout "gui/${uid}" "${plist}" 2>/dev/null || launchctl unload "${plist}" 2>/dev/null || true
    rm -f "${plist}"
    echo "Autostart turned off."
    ;;
  *)
    echo "Usage: autostart.sh on | off"
    exit 1
    ;;
esac
