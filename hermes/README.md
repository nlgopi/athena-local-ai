# Hermes

Athena is a setup on top of [Hermes Agent](https://github.com/NousResearch/hermes-agent). Install Hermes separately before setup. The launcher sets a separate HERMES_HOME. This folder is the Athena-specific part.

- `SOUL.md` is her personality and her safety rules. The installer copies it to `~/athena-clean/hermes/SOUL.md` only when that file is not already there. She is referred to as she. That is intentional.
- `config.yaml` is the shape of the settings that matter. Editing it in git does not change a running Mac. `scripts/install-mac.sh` writes the machine-specific lines into `~/athena-clean/hermes/config.yaml` from `athena.conf`.
- `plugins/athena_hud` publishes listen, think, and speak state for the display, and handles "Bye Athena" and "Athena, stop".
- `plugins/gx10_router` sends heavy requests to the GX10. Host, port, model names, and Mac-only mode come from `~/athena-clean/athena.conf` on each request.

The `api_key: "ollama"` line in `config.yaml` is a dummy. Ollama does not check it.
