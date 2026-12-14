#!/bin/bash
umask 077
export HERMES_HOME="$HOME/athena-clean/hermes"
# OPTIONAL. Needs a running Athena and audio that is not in this repository.
# See optional-tests/README.md. Not run by install or by CI.
A=~/athena-clean; export PATH=~/.local/bin:$A/bin:$PATH
cd ~/.hermes/hermes-agent || exit 1
ATHENA_HUD=0 ".venv/bin/python" - <<'PY' 2>&1 | grep -v -iE "warn|deprecat" | tail -6
import os, sys, subprocess, wave, importlib.util
sys.path.insert(0, os.getcwd())
import numpy as np
spec = importlib.util.spec_from_file_location("athena_hud", os.path.expanduser("~/athena-clean/hermes/plugins/athena_hud/__init__.py"))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
print("pre_llm 'Bye, Athena.' ->", m._pre_llm_call(user_message="Bye, Athena."))
print("pre_llm 'What time is it?' ->", m._pre_llm_call(user_message="What time is it?"))
from tools import wake_word as ww
from tools.wake_word_engines import _SherpaKwsEngine
cfg = dict(ww.load_wake_word_config()); cfg.update(provider="sherpa", phrase="bye athena", profile_routing=False)
eng = _SherpaKwsEngine(cfg)
def test(text):
    t = os.path.expanduser("~/athena-clean/tests/bye.txt"); w = t[:-4] + ".wav"; w16 = t[:-4] + "_16k.wav"
    open(t, "w").write(text); subprocess.run([m._TTS, t, w], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", w, "-ar", "16000", "-ac", "1", w16], check=True)
    with wave.open(w16) as f: a = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16)
    a = np.concatenate([np.zeros(8000, np.int16), a, np.zeros(16000, np.int16)]); eng.reset()
    return any(eng.process(a[i:i+1280]) for i in range(0, len(a) - 1280, 1280))
print("bye-listener hears 'Bye Athena.' ->", test("Bye Athena."))
print("bye-listener ignores 'Hey Athena, what time is it?' ->", not test("Hey Athena, what time is it?"))
PY
echo "== restart Athena"; $A/stop.sh --keep-model; sleep 2; $A/start.sh; sleep 40
echo "== speaker->webcam-mic wake test"; afplay $A/tests/wake_positive.mp3 &
prev=""; for _ in $(seq 1 80); do s=$(sed -E 's/.*"state": "([a-z]+)".*/\1/' $A/run/state.json 2>/dev/null); [ "$s" != "$prev" ] && echo "$(date +%T) $s" && prev=$s; sleep 0.5; done
echo STEP8_DONE
