#!/usr/bin/env bash
# Install Athena on the Mac mini. Safe to run again.
# It checks Homebrew and Ollama, downloads the models, requires preinstalled Hermes,
# and copies the plugins into an isolated profile.
set -euo pipefail

_here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_root="$(cd "${_here}/.." && pwd)"
# shellcheck source=../mac/athena/lib/load-conf.sh
source "${_root}/mac/athena/lib/load-conf.sh"

say() { printf '\n==> %s\n' "$*"; }
ok() { printf '    ok   %s\n' "$*"; }
note() { printf '    ..   %s\n' "$*"; }
die() { printf '    !!   %s\n' "$*" >&2; exit 1; }

usage() {
  cat <<'EOF'
Install Athena on the Mac mini.

  bash scripts/install-mac.sh

The script is safe to run again. It will not overwrite athena.conf,
voice models, or the Hermes personality file if they are already there.
It will refresh the program files and plugins.

Homebrew:  https://brew.sh
Ollama:    brew install ollama
EOF
}

set_hermes() {
  local key="$1"
  local value="$2"
  if hermes config set "${key}" "${value}" >/dev/null 2>&1; then
    ok "Hermes setting ${key}"
  else
    die "Could not apply Hermes setting ${key}. Stop and check your Hermes version."
  fi
}

apply_hermes_config() {
  local del_base del_model
  if athena_mac_only; then
    del_base="http://${OLLAMA_BIND}:${OLLAMA_PORT}/v1"
    del_model="${MAC_MODEL}"
    note "Mac-only mode is on. Hermes helpers will use the Mac, not the GX10."
  else
    del_base="http://${GX10_HOST}:${GX10_PORT}/v1"
    del_model="${GX10_MODEL}"
  fi
  set_hermes model.default "${MAC_MODEL}"
  set_hermes model.provider custom
  set_hermes model.base_url "http://${OLLAMA_BIND}:${OLLAMA_PORT}/v1"
  set_hermes model.context_length "${OLLAMA_CONTEXT_LENGTH}"
  set_hermes delegation.base_url "${del_base}"
  set_hermes delegation.model "${del_model}"
  set_hermes delegation.api_key ollama
  set_hermes delegation.api_mode chat_completions
  set_hermes tts.provider kokoro
  set_hermes tts.providers.kokoro.type command
  set_hermes tts.providers.kokoro.command "${ATHENA_HOME}/bin/athena-tts {input_path} {output_path}"
  set_hermes tts.providers.kokoro.output_format wav
  set_hermes tts.providers.kokoro.timeout 120
  # Keep WAV. macOS afplay cuts OGG clips short.
  set_hermes tts.providers.kokoro.voice_compatible false
  set_hermes wake_word.enabled true
  set_hermes wake_word.phrase "${WAKE_WORD}"
  set_hermes wake_word.start_new_session false
  set_hermes voice.barge_in false
  set_hermes plugins.hook_callback_timeout 300
  set_hermes stt.provider local
  set_hermes stt.local.model small
  set_hermes approvals.mode manual
  set_hermes auth.adopt_external_logins false
  set_hermes memory.memory_enabled false
  set_hermes memory.user_profile_enabled false
  set_hermes platform_toolsets.cli '["clarify"]'
}

pull_model() {
  local model="$1"
  if [[ ! "${model}" =~ ^[A-Za-z0-9._:-]+$ ]]; then
    die "Model name looks unusual: ${model}"
  fi
  if ollama list 2>/dev/null | awk 'NR>1 { print $1 }' | grep -Fx -- "${model}" >/dev/null; then
    ok "Model ${model} is already installed"
    return 0
  fi
  say "Downloading model ${model}. This can take a long time."
  ollama pull "${model}"
  ok "Model ${model} is installed"
}

copy_programs() {
  local name
  for name in start.sh stop.sh jobs.sh voices.sh hud.sh mic-check.sh autostart.sh athena.command kokoro_server.py; do
    cp "${_root}/mac/athena/${name}" "${ATHENA_HOME}/${name}"
    chmod +x "${ATHENA_HOME}/${name}"
  done
  mkdir -p "${ATHENA_HOME}/bin" "${ATHENA_HOME}/lib" "${ATHENA_HOME}/hud" "${ATHENA_HOME}/debug"
  cp "${_root}/mac/athena/lib/load-conf.sh" "${ATHENA_HOME}/lib/load-conf.sh"
  cp "${_root}/mac/athena/bin/athena-tts" "${ATHENA_HOME}/bin/athena-tts"
  cp "${_root}/mac/athena/bin/detach" "${ATHENA_HOME}/bin/detach"
  chmod +x "${ATHENA_HOME}/bin/athena-tts" "${ATHENA_HOME}/bin/detach"
  cp "${_root}/mac/athena/hud/hud.py" "${ATHENA_HOME}/hud/hud.py"
  cp "${_root}/mac/athena/hud/hud.html" "${ATHENA_HOME}/hud/hud.html"
  cp "${_root}/mac/athena/debug/miccheck.py" "${ATHENA_HOME}/debug/miccheck.py"
  cp "${_root}/mac/athena/debug/miccheck.command" "${ATHENA_HOME}/debug/miccheck.command"
  chmod +x "${ATHENA_HOME}/debug/miccheck.command"
  mkdir -p "${ATHENA_HOME}/browser"
  cp "${_root}"/mac/athena/browser/*.py "${ATHENA_HOME}/browser/"
  cp "${_root}/scripts/doctor.sh" "${ATHENA_HOME}/doctor.sh"
  chmod +x "${ATHENA_HOME}/doctor.sh"
  ok "Program files are in ${ATHENA_HOME}"
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

if [[ "$(uname -s)" != "Darwin" ]]; then
  die "This script is for the Mac mini. On the GX10, run: bash scripts/install-gx10.sh"
fi

if ! command -v brew >/dev/null 2>&1; then
  die "Homebrew is not installed. Install it from https://brew.sh and run this script again."
fi
brew_line="$(brew --version 2>/dev/null | awk 'NR == 1 { print; exit }' || true)"
ok "Homebrew is installed (${brew_line:-unknown version})"

if ! command -v ollama >/dev/null 2>&1; then
  die "Ollama is not installed. Install it with: brew install ollama    Then run this script again."
fi
ok "Ollama is installed ($(ollama --version 2>/dev/null || echo unknown version))"

export PATH="${HOME}/.local/bin:${PATH}"
command -v hermes >/dev/null || die "Install Hermes Agent separately first. See docs/setup-guide.md."
command -v git >/dev/null 2>&1 || die "Git is not installed. Hermes needs it. Install the Xcode command line tools, then run this script again."
command -v curl >/dev/null 2>&1 || die "curl is not installed."
command -v python3 >/dev/null 2>&1 || die "python3 is not installed. Install it with: brew install python"

if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
  die "python3 is older than 3.10. Install a newer Python, then run this script again."
fi

ATHENA_HOME="${ATHENA_HOME:-${HOME}/athena-clean}"
mkdir -p "${ATHENA_HOME}/bin" "${ATHENA_HOME}/hud" "${ATHENA_HOME}/run" "${ATHENA_HOME}/logs" \
  "${ATHENA_HOME}/kokoro" "${ATHENA_HOME}/lib" "${ATHENA_HOME}/debug" "${ATHENA_HOME}/results"

if [[ ! -f "${ATHENA_HOME}/athena.conf" ]]; then
  cp "${_root}/athena.conf.example" "${ATHENA_HOME}/athena.conf"
  say "Created ${ATHENA_HOME}/athena.conf from the example."
  note "Edit it if your cable addresses differ. A later run will not overwrite it."
else
  ok "Settings already exist at ${ATHENA_HOME}/athena.conf (left unchanged)"
fi
athena_reload_conf "${ATHENA_HOME}/athena.conf"

copy_programs

ln -sfn "$(command -v ollama)" "${ATHENA_HOME}/bin/ollama"
ok "Ollama is linked at ${ATHENA_HOME}/bin/ollama"

pull_model "${JUDGE_MODEL}"
if [[ "${MAC_MODEL}" != "${JUDGE_MODEL}" ]]; then
  pull_model "${MAC_MODEL}"
fi

if [[ -s "${ATHENA_HOME}/kokoro/kokoro-v1.0.onnx" ]]; then
  ok "Kokoro voice model is already downloaded"
else
  say "Downloading the Kokoro voice model. This is a large file."
  curl --proto "=https" --proto-redir "=https" -fL --retry 3 -o "${ATHENA_HOME}/kokoro/kokoro-v1.0.onnx" "${KOKORO_MODEL_URL}"
  ok "Kokoro voice model downloaded"
fi
if [[ -s "${ATHENA_HOME}/kokoro/voices-v1.0.bin" ]]; then
  ok "Kokoro voice list is already downloaded"
else
  say "Downloading the Kokoro voice list."
  curl --proto "=https" --proto-redir "=https" -fL --retry 3 -o "${ATHENA_HOME}/kokoro/voices-v1.0.bin" "${KOKORO_VOICES_URL}"
  ok "Kokoro voice list downloaded"
fi

if [[ ! -x "${ATHENA_HOME}/venv/bin/python" ]]; then
  say "Creating a Python environment for the voice and the display."
  python3 -m venv "${ATHENA_HOME}/venv"
else
  ok "Python environment already exists"
fi
if "${ATHENA_HOME}/venv/bin/python" -c 'import kokoro_onnx, webview, sounddevice' >/dev/null 2>&1; then
  ok "Voice and display libraries are already installed"
else
  say "Installing the voice and display libraries."
  "${ATHENA_HOME}/venv/bin/python" -m pip install --upgrade pip >>"${ATHENA_HOME}/logs/venv.log" 2>&1
  "${ATHENA_HOME}/venv/bin/python" -m pip install kokoro-onnx pywebview sounddevice >>"${ATHENA_HOME}/logs/venv.log" 2>&1
  ok "Libraries installed. Log: ${ATHENA_HOME}/logs/venv.log"
fi

# Voice browsing is optional. Nothing is installed for it unless WEB_VOICE=on in athena.conf.
if [[ "${WEB_VOICE}" == "on" ]]; then
  browser_python=""
  for candidate in python3.14 python3.13 python3.12 python3; do
    if command -v "${candidate}" >/dev/null 2>&1 && "${candidate}" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)'; then
      browser_python="$(command -v "${candidate}")"
      break
    fi
  done
  if [[ -z "${browser_python}" ]]; then
    note "Voice browsing needs Python 3.12 or newer. Install it with: brew install python@3.12    Then run this script again."
  elif [[ ! -d "/Applications/Google Chrome.app" ]]; then
    note "Voice browsing needs Google Chrome in the Applications folder. Install it, then run this script again."
  else
    if [[ ! -x "${ATHENA_HOME}/browser/env/bin/python" ]]; then
      say "Creating a Python environment for voice browsing."
      "${browser_python}" -m venv "${ATHENA_HOME}/browser/env"
    fi
    if "${ATHENA_HOME}/browser/env/bin/python" -c 'import playwright, certifi' >/dev/null 2>&1; then
      ok "Browser libraries are already installed"
    else
      say "Installing the browser libraries (Playwright drives the Chrome you already have)."
      "${ATHENA_HOME}/browser/env/bin/python" -m pip install --upgrade pip >>"${ATHENA_HOME}/logs/venv.log" 2>&1
      "${ATHENA_HOME}/browser/env/bin/python" -m pip install playwright certifi >>"${ATHENA_HOME}/logs/venv.log" 2>&1
      ok "Browser libraries installed"
    fi
  fi
else
  ok "Voice browsing is off (WEB_VOICE=off). Nothing was installed for it."
fi

mkdir -p "${HERMES_HOME}/plugins"
rm -rf "${HERMES_HOME}/plugins/athena_hud" "${HERMES_HOME}/plugins/gx10_router"
cp -R "${_root}/hermes/plugins/athena_hud" "${HERMES_HOME}/plugins/athena_hud"
cp -R "${_root}/hermes/plugins/gx10_router" "${HERMES_HOME}/plugins/gx10_router"
ok "Plugins copied to ${HERMES_HOME}/plugins"

if [[ ! -f "${HERMES_HOME}/SOUL.md" ]]; then
  cp "${_root}/hermes/SOUL.md" "${HERMES_HOME}/SOUL.md"
  ok "Installed the personality file at ${HERMES_HOME}/SOUL.md"
else
  ok "Left the existing personality file at ${HERMES_HOME}/SOUL.md"
fi

hermes plugins enable gx10_router || die "Cannot enable the tool guard"
hermes plugins enable athena_hud || die "Cannot enable the voice plugin"
apply_hermes_config
note "Login start is optional. Run ~/athena-clean/autostart.sh on to enable it."

say "Mac install finished."
if athena_mac_only; then
  note "Mac-only mode is on, so the GX10 is not required. See docs/mac-only-mode.md."
else
  note "On the GX10, run: bash scripts/install-gx10.sh"
fi
note "Then check everything with: bash scripts/doctor.sh"
note "Start Athena with: ${ATHENA_HOME}/start.sh"
