# Athena
*Experimental personal project*

[Changelog](CHANGELOG.md) · [Release and privacy checks](docs/releases.md)

**New to local AI?** [Run your first local model on a Mac](docs/first-model.md). Start with a small text model, then add voice or a second computer when you are ready.

Athena is a voice assistant that runs in your house, on computers you own. You say "Hey Athena", and she answers out loud. A small model on a Mac mini decides whether the question is easy or hard. Easy questions stay on the Mac. Hard questions go across a direct Ethernet cable to an ASUS Ascent GX10, which runs the large models. The default models run locally. See [security and privacy](SECURITY.md) before using a microphone.

The Mac mini is the part you talk to. It runs the Hermes Agent, the wake word, Kokoro text-to-speech, an on-screen display, and Ollama. The small routing model is `qwen3.5:4b-q8_0`. The Mac also keeps a larger local model, `qwen3.6:35b-a3b`, for answers that stay on the Mac.

The GX10 is the part that does the heavy thinking. It is an NVIDIA GB10 machine with 128 GB of unified memory, running DGX OS (Ubuntu 24.04). Ollama there serves `qwen3.6:35b-a3b` (about 87 tokens per second on the day it was set up, median 95.8 across the saved replies) and `qwen3-coder:30b`. The exact figures are in [docs/hardware-facts.md](docs/hardware-facts.md). An optional web page (Open WebUI) can show the same models in a browser on the GX10. Athena does not need that page.

The two machines are joined by a 2.5 gigabit Ethernet cable, with no router on that cable. The example addresses are **192.168.246.1** for the Mac and **192.168.246.2** for the GX10. A small background service on the GX10 (`socat`) lets the Mac reach Ollama on the cable address only. Wi-Fi is left alone and is not used for this.

You can run the Mac on its own. It is slower and better suited to smaller models. See [docs/mac-only-mode.md](docs/mac-only-mode.md).

**Review build · advice only.** Athena can explain a task or draft code. The launcher restricts tools and the router blocks tool calls. Voice confirmation cannot promote a generated plan to a command. This build still needs testing on the target hardware.

**One optional exception: voice browsing.** It is off by default. With `WEB_VOICE=on`, Athena can open and use websites in a separate Chrome incognito window, and search words go to public search services. See [voice browsing](docs/voice-browser.md) before turning it on.

## How the pieces fit

```mermaid
flowchart LR
  you[You] -->|say Hey Athena| mac[Mac mini]
  mac --> judge[Small model picks a route]
  judge -->|quick question| local[Mac model answers]
  judge -->|heavy question| cable[Direct Ethernet cable]
  cable --> gx[ASUS Ascent GX10]
  gx --> big[Large model answers]
  local --> voice[Kokoro speaks the reply]
  big --> voice
  mac --> hud[On-screen display]
```

## What you can do

- Say "Hey Athena" and talk. She answers out loud, in the voice you pick.
- See a full-screen display while she listens, thinks, or speaks. You can turn it off.
- Let a small model choose the route. Say "use the GX10" or "do it locally" when you want to overrule her.
- With opt-in result storage, keep talking while a hard question runs in the background. Ask "what are you working on?" or "cancel job 2".
- While the display is open, use **×** to hide one finished job, **Clear finished** to hide all finished jobs or **Restore** to bring back hidden cards still in the list. These choices last until the display reloads. They leave work and saved answers intact. The display shows recognized model tags reported by the GX10 and omits custom aliases.
- If the GX10 is off or unplugged, the Mac answers instead. You get no error, just a slower reply.
- Ask for step-by-step guidance and review any suggested commands yourself.
- Open an optional browser page on the GX10 if you want to type to the models directly.
- With optional voice browsing turned on, say "open example.org", "look for appointments" or "check this page for bugs". Anything that sends, books or buys waits for your yes.

## Quick start for two computers

You need the two computers, a microphone (the Mac mini does not have one built in), a speaker, and a cable between the Ethernet ports. Full detail is in the [setup guide](docs/setup-guide.md).

1. Clone this repository on each machine. Install [Hermes Agent](https://github.com/NousResearch/hermes-agent) separately on the Mac. Use a dedicated account for testing.
2. On the Mac mini, run `bash scripts/install-mac.sh`. The first run copies `athena.conf.example` to `athena.conf`. Change the addresses in `athena.conf` if the example ones do not suit your cable. Later runs leave that file alone.
3. Plug in the cable and give the two ends the addresses in your settings file. The setup guide has the commands.
4. On the GX10, run `bash scripts/install-gx10.sh`. Use the same addresses and model names as on the Mac. The script asks before it uses an administrator password, and only if a helper program is missing.
5. On the Mac, run `bash scripts/doctor.sh`. It checks the models, the services, and the cable.
6. Start Athena with `~/athena-clean/start.sh`. Say "Hey Athena".

She can also start when you log in. Enable this explicitly with `~/athena-clean/autostart.sh on`. Stop her with `~/athena-clean/stop.sh`.

## Settings

Every switch lives in one file: [`athena.conf.example`](athena.conf.example). The install scripts copy it to `athena.conf`. That copy is not committed. The scripts, the voice server, and the router all read it.

The switches people change most often:

| Setting | What it does |
|---|---|
| `MAC_ONLY` and `GX10` | `MAC_ONLY=on` and `GX10=off` keep every new request on the Mac |
| `GX10_HOST`, `GX10_PORT` | Where the Mac finds the GX10 |
| `MAC_MODEL`, `JUDGE_MODEL`, `GX10_MODEL` | Which models to use |
| `VOICE`, `SPEED`, `WAKE_WORD` | How she sounds, and the wake phrase |
| `WEB_VOICE` | `on` turns on [voice browsing](docs/voice-browser.md). It is `off` unless you change it |
| `OLLAMA_NUM_PARALLEL`, `GX10_PARALLEL` | How many heavy requests run at once, and how many jobs Athena may dispatch |

## Guides

- [Setup guide](docs/setup-guide.md) — step by step, from the cable to the first "Hey Athena"
- [Why this hardware](docs/why-this-hardware.md) — why a Mac mini and a GX10, and other machines with honest tradeoffs
- [Mac-only mode](docs/mac-only-mode.md) — run everything on the Mac, and the exact settings to turn routing off
- [Voice browsing](docs/voice-browser.md) — optional: open and use websites by voice, and what that changes for privacy
- [Hardware facts](docs/hardware-facts.md) — the only measured speeds in this repository
- [Roadmap](ROADMAP.md) — faster parallel jobs, and connectors for mail, calendar, documents, invoices, and contacts

## What is in this repository

- `scripts/` — install the Mac, install the GX10, and run a health check
- `mac/` — what runs on the Mac mini after install (start, stop, voice, display)
- `hermes/` — Athena's personality, the Hermes settings shape, and the two plugins
- `gx10/` — the cable-link service, an optional parallel setting, and the optional web page
- `docs/` — the guides above
- `optional-tests/` — old checks that need a running Athena, a speaker, or audio that is not in this repository. They are not part of install and they are not run automatically.

Model files, recordings, logs, browser reports and `athena.conf` are ignored by git. Do not add them.

## Privacy

The wake listener can hear nearby speech. Transcript debug logging and automatic answer saving are disabled. Hermes can still store local session history. To opt into background jobs set both `SAVE_RESULTS=on` and `BACKGROUND=on`. See [retention and trust boundaries](SECURITY.md).


Athena is meant to stay local. Do not commit real host names, email addresses, tokens, recordings, or your `athena.conf` if you have changed it. Placeholders in the docs are `mac-mini.local` and `gx10.local`. The cable addresses `192.168.246.1` and `192.168.246.2` are examples for a cable with no router. A GitHub Action runs [gitleaks](.gitleaks.toml) and shellcheck on pull requests.

## License

[MIT](LICENSE). Copyright Athena contributors.
