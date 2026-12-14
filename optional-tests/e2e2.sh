#!/bin/bash
umask 077
export HERMES_HOME="$HOME/athena-clean/hermes"
# OPTIONAL. Needs a running Athena and audio that is not in this repository.
# See optional-tests/README.md. Not run by install or by CI.
# Athena end-to-end voice test v2 (plays generated voices through the speaker into the webcam mic).
A=~/athena-clean; mkdir -p "$A/tests"; cd "$A/tests" || exit 1
mk(){ echo "$2" > t.txt; curl -sf --data-binary @t.txt "http://127.0.0.1:8880/tts?voice=$1" -o "$3"; }
st(){ sed -E 's/.*"state": "([a-z]+)".*/\1/' $A/run/state.json 2>/dev/null; }
mon(){ prev=""; end=$((SECONDS+$1)); while [ $SECONDS -lt $end ]; do s=$(st); [ "$s" != "$prev" ] && echo "  $(date +%T) $s" && prev=$s; [ -n "$2" ] && [ "$s" = "$2" ] && return 0; sleep 0.3; done; echo "  (timeout waiting for ${2:-end})"; }
echo "== clean stop/start $(date +%T)"; $A/stop.sh; sleep 3; START=$(date +%H:%M:%S); $A/start.sh; sleep 35
mk am_adam "Hey Athena." w1.wav; mk am_adam "What time is it?" q1.wav
mk am_michael "Hey Athena, what is two plus two?" ob.wav
mk am_adam "Hey Athena, tell me a story about a cat in about six sentences." s1.wav
mk am_adam "Athena, stop." stop.wav; mk am_adam "Bye Athena." bye.wav
mk am_michael "We looked at the dashboard and then hey Athena came up in the notes." neg.wav
echo "== T1 wake alone, stay silent (expect 'didn't catch that'), then ask $(date +%T)"
afplay w1.wav; mon 12 listening; mon 15 speaking; mon 8 listening; sleep 1; afplay q1.wav; mon 40 speaking; mon 40 listening; echo "  (silence, expect Standing by)"; mon 40 idle
sleep 6
echo "== T2 one-breath request $(date +%T)"; afplay ob.wav; mon 15 thinking; mon 40 speaking; mon 40 listening
echo "  bye while listening"; afplay bye.wav; mon 30 idle
sleep 6
echo "== T3 interrupt while she talks, then bye $(date +%T)"; afplay s1.wav; mon 60 speaking; sleep 3; afplay stop.wav; mon 20 listening; sleep 1; afplay bye.wav; mon 30 idle
sleep 6
echo "== T4 negative: name mid-sentence (expect no wake) $(date +%T)"; afplay neg.wav; mon 10 listening
sleep 4
echo "== T5 wake works again after all that $(date +%T)"; afplay w1.wav; mon 12 listening; afplay bye.wav; mon 30 idle
echo "== T6 Esc on the visual while listening (expect idle) $(date +%T)"; afplay w1.wav; mon 12 listening; sleep 2; date > $A/run/dismiss; mon 10 idle
echo "== ollama"; awk -v t="$START" '{split($4,a," "); print}' $A/logs/ollama.log | grep chat/completions | tail -8
echo "hermes pid alive: $(kill -0 "$(cat "$A/run/hermes.pid")" 2>/dev/null && echo yes || echo no)"; echo E2E_DONE
