#!/usr/bin/env bash
# Print the microphone Athena will use: the macOS default input.
# The Mac mini has no built-in microphone.
set -euo pipefail

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "mic-check.sh is for the Mac mini." >&2
  exit 1
fi

dev="$(system_profiler SPAudioDataType 2>/dev/null | awk '
  /^        [^ ].*:$/ { n = $0; sub(/^ +/, "", n); sub(/:$/, "", n) }
  /Default Input Device: Yes/ { print n }
')"

if [[ -n "${dev}" ]]; then
  echo "Microphone: ${dev} (macOS default input)"
else
  echo "WARNING: no microphone found. The Mac mini has no built-in mic."
  echo "Plug in a USB microphone or webcam, or pair a headset."
  echo "Then pick it in System Settings > Sound > Input and run start.sh again."
  exit 1
fi
