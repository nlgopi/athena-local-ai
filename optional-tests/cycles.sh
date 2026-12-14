#!/bin/bash
umask 077
export HERMES_HOME="$HOME/athena-clean/hermes"
# OPTIONAL. Needs a running Athena and audio that is not in this repository.
# See optional-tests/README.md. Not run by install or by CI.
# N cycles of "Hey Athena, what time is it?" -> answer -> "Bye Athena" -> wait 5 s. Each must wake.
A=~/athena-clean; mkdir -p "$A/tests"; cd "$A/tests" || exit 1; N=${1:-5}
st(){ sed -E 's/.*"state": "([a-z]+)".*/\1/' $A/run/state.json; }
w(){ for _ in $(seq 1 "$2"); do [ "$(st)" = "$1" ] && return 0; sleep 0.5; done; return 1; }
V=(am_adam bm_george am_michael bm_lewis am_eric)
for v in "${V[@]}"; do [ -f "wt_$v.wav" ] || { echo "Hey Athena, what time is it?" > t.txt; curl -sf --data-binary @t.txt "http://127.0.0.1:8880/tts?voice=$v" -o "wt_$v.wav"; }; done
ok=0
for r in $(seq 1 "$N"); do v=${V[$(( (r-1) % 5 ))]}; t0=$(date +%T); afplay "wt_$v.wav"
  if w speaking 40; then
     w listening 40; sleep 1; afplay bye.wav; if w idle 20; then ok=$((ok+1)); echo "cycle $r ($v) $t0: woke, answered, bye -> hidden"; else echo "cycle $r: bye did not close"; fi
  else echo "cycle $r ($v) $t0: DID NOT WAKE/ANSWER"; fi
  sleep 5; done
echo "RESULT $ok/$N"; echo "listener: $(cat $A/run/supervisor.json)"
