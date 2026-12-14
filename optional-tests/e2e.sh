#!/bin/bash
umask 077
export HERMES_HOME="$HOME/athena-clean/hermes"
# OPTIONAL. Needs a running Athena and audio that is not in this repository.
# See optional-tests/README.md. Not run by install or by CI.
A=~/athena-clean; mkdir -p "$A/tests"; cd "$A/tests" || exit 1
mk(){ echo "$2" > t.txt; curl -sf --data-binary @t.txt "http://127.0.0.1:8880/tts?voice=$1" -o "$3"; }
mon(){ prev=""; end=$((SECONDS+$1)); while [ $SECONDS -lt $end ]; do s=$(sed -E 's/.*"state": "([a-z]+)".*/\1/' $A/run/state.json 2>/dev/null); [ "$s" != "$prev" ] && echo "  $(date +%T) $s" && prev=$s; [ -n "$2" ] && [ "$s" = "$2" ] && return 0; sleep 0.3; done; }
echo "== clean stop/start $(date +%T)"; $A/stop.sh; sleep 3; $A/start.sh; sleep 40
mk am_adam "Hey Athena." w1.wav; mk am_adam "What time is it?" q1.wav; mk am_michael "Hey Athena, tell me a short story about a cat in three sentences." s1.wav; mk am_adam "What is two plus two?" q2.wav; mk bm_george "Hey Athena." w2.wav
echo "== T1 wake, pause, question $(date +%T)"; afplay w1.wav; mon 10 listening; sleep 1; afplay q1.wav; mon 70 idle
echo "== T2 one-breath + interruption while she speaks $(date +%T)"; afplay s1.wav; mon 60 speaking; sleep 1; afplay q2.wav; mon 90 idle
echo "== T3 second wake then silence $(date +%T)"; sleep 3; afplay w2.wav; mon 10 listening; mon 60 idle
echo "hermes pid alive: $(kill -0 "$(cat "$A/run/hermes.pid")" 2>/dev/null && echo yes || echo no)"; echo E2E_DONE
