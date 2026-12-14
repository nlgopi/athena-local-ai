# Optional tests

**These scripts are optional. They are not part of install, they are not run by `doctor.sh`, and GitHub does not run them.**

They came from the machine Athena was built on. They need a running Athena, a speaker, a microphone, or both. Several of them **create or expect audio clips that are not in this repository**. A fresh checkout cannot pass them. Do not treat a failure here as a broken install.

### Wake-word benchmark without microphone access

`hitrate.py` uses 20 synthetic wake phrases and six negative examples. It sends fixed phrases to Kokoro on loopback port 8880. It processes the generated audio in memory and prints detection counts. It does not play sound, listen to the room or save audio and transcripts. It measures synthetic speech only. Use the separate `~/athena-clean/debug/miccheck.command` for live microphone levels.

Start the local Kokoro server with `~/athena-clean/voices.sh list` if necessary. Leave the Athena listener stopped. From the repository root, run `~/.hermes/hermes-agent/.venv/bin/python optional-tests/hitrate.py` with the Hermes environment that includes NumPy, faster-whisper and the wake engine. The Whisper small model must already be cached locally. If Hermes is installed elsewhere, use that environment and update the source path as needed.

Older versions may have left `session.wav` and `results.json` in `~/athena-clean/tests/hitrate/`. Check those files privately before sharing diagnostics. This change leaves existing files untouched.

### Other checks

The live tests below can play sound, activate Athena or use the microphone. Get permission from people nearby before running them.

| Script | What it needs |
|---|---|
| `judge_test.py` | Ollama on the Mac with the judge model. No audio file. |
| `router_test.py` | The installed router plugin and the judge model. No audio file. It does not call the GX10. |
| `cycles.sh`, `e2e.sh`, `e2e2.sh`, `longtest.sh` | A running Athena, the voice server, speakers, and a microphone. They generate speech clips at run time. |
| `voice_test.py`, `step8.sh` | The same, plus Hermes internals. They record or play audio that is not shipped here. |

`judge_test.py` and `router_test.py` need no audio. They still need the models downloaded and Ollama running, so they are not a default check.

If a script looks for a `.wav` that is not there, that file was left out on purpose.
