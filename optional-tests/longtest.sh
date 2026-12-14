#!/bin/bash
umask 077
export HERMES_HOME="$HOME/athena-clean/hermes"
# OPTIONAL. Needs a running Athena and audio that is not in this repository.
# See optional-tests/README.md. Not run by install or by CI.
# Long-answer playback test: asks Athena for a 6-sentence answer and checks every audio clip she plays
# runs to its full length (afplay lifetime vs file duration).
A=~/athena-clean; mkdir -p "$A/tests"; cd "$A/tests" || exit 1
st(){ sed -E 's/.*"state": "([a-z]+)".*/\1/' $A/run/state.json; }
echo "Hey Athena, explain in exactly six full sentences how a rainbow forms." > t.txt
curl -sf --data-binary @t.txt "http://127.0.0.1:8880/tts?voice=am_adam" -o long_q.wav
monitor="$(mktemp)" || exit 1
export monitor
trap 'rm -f "$monitor"' EXIT
/usr/bin/python3 - <<'PY' &
import subprocess, time, os
seen, out, end = {}, open(os.environ["monitor"], "a"), time.time() + 150
ffp = os.path.expanduser("~/athena-clean/bin/ffprobe")
while time.time() < end:
    pids = subprocess.run(["pgrep", "-x", "afplay"], capture_output=True, text=True).stdout.split()
    for p in pids:
        if p not in seen:
            f = subprocess.run(["ps", "-o", "args=", "-p", p], capture_output=True, text=True).stdout.split()[-1:] or ["?"]
            d = subprocess.run([ffp, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f[0]], capture_output=True, text=True).stdout.strip()
            seen[p] = (f[0], d, time.time())
    for p, v in list(seen.items()):
        if v and p not in pids:
            out.write(f"{os.path.basename(v[0])} file={v[1] or '?'}s played={time.time() - v[2]:.1f}s\n"); out.flush()
            seen[p] = None
    time.sleep(0.1)
PY
MON=$!
sleep 1; afplay long_q.wav
prev=""; end=$((SECONDS+140)); while [ $SECONDS -lt $end ]; do s=$(st); [ "$s" != "$prev" ] && echo "  $(date +%T) $s" && prev=$s; [ "$s" = listening ] && [ -n "$spoke" ] && break; [ "$s" = speaking ] && spoke=1; sleep 0.3; done
sleep 2; afplay bye.wav; sleep 6; kill $MON 2>/dev/null
echo "== clips played (file length vs how long it actually played)"; grep -v "long_q\|bye.wav" "$monitor"
