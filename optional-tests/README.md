# Optional tests

**These scripts are optional. They are not part of install, they are not run by `doctor.sh`, and GitHub does not run them.**

They came from the machine Athena was built on. They need a running Athena, a speaker, a microphone, or both. Several of them **create or expect audio clips that are not in this repository**. A fresh checkout cannot pass them. Do not treat a failure here as a broken install.

Run them only on the Mac, with Athena already started, and only when you are ready for sound to play.

| Script | What it needs |
|---|---|
| `judge_test.py` | Ollama on the Mac with the judge model. No audio file. |
| `router_test.py` | The installed router plugin and the judge model. No audio file. It does not call the GX10. |
| `cycles.sh`, `e2e.sh`, `e2e2.sh`, `longtest.sh` | A running Athena, the voice server, speakers, and a microphone. They generate speech clips at run time. |
| `hitrate.py`, `voice_test.py`, `step8.sh` | The same, plus Hermes internals. They record or play audio that is not shipped here. |

`judge_test.py` and `router_test.py` are the only ones that do not need a sound file. They still need the models downloaded and Ollama running, so they are not a default check.

If a script looks for a `.wav` that is not there, that file was left out on purpose.
