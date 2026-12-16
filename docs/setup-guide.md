# Setup guide

This is the path from a fresh checkout to saying "Hey Athena". It assumes you are not a programmer. Each step says what to do, then the command or the click.

For a first experiment without voice or a second machine, [try one small model](first-model.md).

The full setup uses two computers.

- **Mac mini** (`mac-mini.local` in these docs). She listens and speaks here.
- **ASUS Ascent GX10** (`gx10.local`). The large models run here.

A direct Ethernet cable joins them. The example addresses, which you can change in `athena.conf`, are **192.168.246.1** on the Mac and **192.168.246.2** on the GX10. There is no router on that cable. Wi-Fi stays as it is and is not part of Athena.

If you only have the Mac, skip the GX10 steps and follow [mac-only-mode.md](mac-only-mode.md) before you run the Mac installer.

## 1. What you need

- A Mac mini, a microphone, and a speaker. The Mac mini has no built-in microphone. A USB microphone or a webcam with a mic is enough. Pick it in System Settings, Sound, Input.
- The GX10, if you want the fast large models. It should already be able to reach the internet on Wi-Fi or another port, so it can download models. The Athena cable is a second port, only for the Mac.
- An Ethernet cable between the two wired ports. A normal cable is fine. The ports in the notes were 2.5 gigabit.
- This repository, cloned on both machines.
- On the Mac: [Homebrew](https://brew.sh) and [Ollama](https://ollama.com). The install script checks for both and stops with the exact command if one is missing. It does not install Homebrew for you.
- On the GX10: Ollama, installed from the official Linux installer, and systemd. The cable link also needs a small program called `socat`. The GX10 script asks before it uses `sudo` to install `socat`, and only if `socat` is missing.

The models are large. On the Mac, the small one is about 5.2 GB and the local one is about 23 GB. On the GX10, the main model is about 22 GB and the coder model is about 18 GB. The first install takes a while.

Names you will see:

- Install [Hermes Agent](https://github.com/NousResearch/hermes-agent) separately. Check that its CLI supports `--toolsets clarify` and the pre-tool hook. The reference setup used Hermes 0.23.2.
- **Ollama** serves the models. The Mac in the notes used Ollama 0.40.16. The GX10 used 0.40.15. Any current Ollama that can pull these model names is fine.
- **Kokoro** is the voice. The installer downloads the voice files.
- **The display** is a full-screen picture that shows when she is listening, thinking, or speaking. It is optional.

## 2. The settings file

Open `athena.conf.example` in the repository. You can leave the example values if you use the cable addresses below.

On each machine the installer copies that file to `~/athena-clean/athena.conf` the first time. Edit `~/athena-clean/athena.conf` after that. A later install will not overwrite it. Keep the two copies in step: same addresses, same model names. The file is not committed to git.

Lines you are likely to touch:

- `MAC_CABLE_IP` and `GX10_CABLE_IP` — the two ends of the cable
- `GX10_HOST` and `GX10_PORT` — where the Mac sends heavy work. `GX10_HOST` should be the GX10's cable address (`192.168.246.2` in the example), and `GX10_PORT` is `11434`
- `MAC_ONLY` — leave this `off` unless you are running without the GX10
- `VOICE` and `WAKE_WORD` — how she sounds, and the phrase that wakes her

Do not put a comment on the same line as a value. Put comments on their own lines. Quote a value only when it has a space. The wake word is already quoted.

## 3. Connect the cable

Do this before you expect the health check to pass. Internet should stay on Wi-Fi (or on a different port). The cable must not become the way either machine reaches the internet.

**On the Mac**

1. Plug the cable into the Ethernet port.
2. Open Terminal.
3. See the name of the wired port. It is often "Ethernet". It is not always `en0`.

```bash
networksetup -listallhardwareports
```

4. Give that port the Mac's cable address. The example uses the service name Ethernet and `192.168.246.1`. Use your `MAC_CABLE_IP` if you changed it. Replace `Ethernet` if your list shows another name.

```bash
networksetup -setmanual Ethernet 192.168.246.1 255.255.255.0
```

**On the GX10**

1. Plug in the other end.
2. Find the wired port. Names differ. In one setup the port was `enP7s7`. Yours may not be. Unplug and plug the cable and see which name changes:

```bash
ip -br link
```

3. Give that connection a fixed address, no gateway, and tell the system not to use it as the default route. Replace the connection name, and use your `GX10_CABLE_IP` if you changed it.

```bash
nmcli con mod "Wired connection 1" \
  connection.id athena-link \
  ipv4.method manual \
  ipv4.addresses 192.168.246.2/24 \
  ipv4.gateway "" \
  ipv4.never-default yes \
  ipv4.ignore-auto-dns yes \
  ipv6.method link-local \
  connection.autoconnect yes
nmcli con up athena-link
```

`ipv4.never-default yes` is what keeps your internet on Wi-Fi.

To put the ports back to automatic later:

```bash
networksetup -setdhcp Ethernet
```

```bash
nmcli con mod athena-link ipv4.method auto
nmcli con up athena-link
```

## 4. Install on the Mac

In the repository folder:

```bash
bash scripts/install-mac.sh
```

The script is safe to run again. It tells you what it found and what it skipped.

What it does:

1. Checks that you are on a Mac, and that Homebrew, Ollama, git, and Python 3.10 or newer are installed. If Homebrew or Ollama is missing, it stops and tells you the command. It does not install them itself.
2. Creates `~/athena-clean/athena.conf` from the example, if you do not already have one.
3. Copies the start, stop, voice, and display scripts into `~/athena-clean`.
4. Downloads `JUDGE_MODEL` and `MAC_MODEL` if they are not already in Ollama.
5. Downloads the Kokoro voice files, and creates a small Python environment for the voice and the display.
6. Requires Hermes on PATH. The installer never downloads a shell script to run it.
7. Copies the two plugins, `athena_hud` and `gx10_router`, into `~/athena-clean/hermes/plugins`.
8. Copies `hermes/SOUL.md` to `~/athena-clean/hermes/SOUL.md` only if you do not already have a personality file. That file is her voice and her rules. She is referred to as she. That is intentional. Edit it if you want a different tone.
9. Writes the Hermes settings that must match `athena.conf`: the model, the GX10 address, the voice command, the wake phrase, and a long enough timeout for a slow answer. Speech is kept as WAV. An older bug cut long sentences short when speech was converted to another format.
10. Leaves login start off unless you run `~/athena-clean/autostart.sh on`.

The launcher requests the clarify toolset. The router vetoes calls to all tools. Keep the plugin enabled even in Mac-only mode.

## 5. Install on the GX10

In the repository folder on the GX10:

```bash
bash scripts/install-gx10.sh
```

What it does:

1. Stops immediately if Ollama or Python is missing. It does not write any files until those checks pass. Installing Ollama on Linux uses the official installer, which asks for your password. This script does not run that installer.
2. If `socat` is missing, it prints the `sudo` command and continues only if you type `yes`. In a non-interactive shell it prints the command and stops.
3. Creates `~/athena-clean/athena.conf` from the example, if needed. Use the same file contents as on the Mac.
4. Installs a **user** service called `athena-ollama-link`. It does not change Ollama's own service, and it does not need a password. Ollama keeps listening on 127.0.0.1 only. The link listens on the cable address and accepts only the configured Mac cable address (`192.168.246.1/32` in the example).
5. Downloads `GX10_MODEL` and `GX10_CODER_MODEL` if they are not already installed.
6. Writes an optional Docker compose file for Open WebUI under `~/athena-clean/open-webui/`. It does not start Docker.

The relay runs in your login session. This installer leaves boot-time lingering unchanged.

The example assumes one generation slot. Changing that needs a password and is not part of the install. See `gx10/systemd/ollama.service.d/parallel.conf.example` and the [roadmap](../ROADMAP.md).

## 6. The optional web page

Open WebUI is a browser window onto the same models. Athena does not use it. On the machine these notes came from it was Docker, version 0.13.3, on 127.0.0.1 port 8080. No compose file was found there, so the one in this repository is new.

When you want it, and Docker is installed:

```bash
docker compose -f ~/athena-clean/open-webui/docker-compose.yml up -d
```

Open `http://127.0.0.1:8080` on the GX10. It is not published on the cable or on Wi-Fi. Ollama only listens on localhost, so the container uses the host's network in order to reach it.

## 7. Check, then start

On the Mac:

```bash
bash scripts/doctor.sh
~/athena-clean/start.sh
```

`doctor.sh` checks that Ollama answers, that the models are installed, that the voice and Hermes are up, and that the Mac can reach the GX10. After a fresh install, Hermes and the voice may be down until `start.sh`. The messages say so. On the GX10, `~/athena-clean/doctor.sh` checks Ollama, the models, and the cable link. Open WebUI is mentioned and is not required.

`start.sh` is safe to run twice. It starts Ollama if needed, starts the voice, starts the display if `HUD=on`, and opens Athena in a Terminal window. Leave that window open. Closing it stops her. That is deliberate, so a restart does not pop up new windows on its own.

Try a short question followed by a longer one. The HUD shows progress. Transcript logging is disabled.

macOS sometimes blocks an app from reaching other computers on the local network. Athena's own Terminal is the one that talks to the GX10. If a check fails only inside a different app, run it from Terminal.

## 8. How a question is routed

For each thing you say, the small model on the Mac picks one of three routes. This takes about half a second in the notes.

- **Local.** The Mac answers short questions.
- **GX10.** The GX10 drafts a detailed answer using just the current request.
- **Mac and GX10.** Requests involving Mac actions receive written guidance only.

You can overrule her. "Use the GX10" or "think hard" sends the request across. "Do it locally" or "don't use the GX10" keeps it on the Mac.

Background mode is off by default. Set both `BACKGROUND=on` and `SAVE_RESULTS=on` to enable it.

Ask for status, cancellation or a summary. With saving enabled, say “Read job two” for a summary or “Read the full report for job two” for its text. “Read the latest report” selects by completion time. The reader omits fenced code, refuses expired files and directs answers larger than 24,000 bytes to the screen. Hermes may limit spoken length. To view an answer, use the commands below.

Useful commands:

```bash
~/athena-clean/jobs.sh
~/athena-clean/jobs.sh show 2
~/athena-clean/jobs.sh cancel 2
```

Switches in `athena.conf`, read on the next request, no restart:

| Line | Effect |
|---|---|
| `GX10=off` or `MAC_ONLY=on` | Stop sending new work to the GX10. See [mac-only-mode.md](mac-only-mode.md) for the Hermes file as well. |
| `ROUTER=rules` | Use keyword rules instead of the small model |
| `BACKGROUND=off` | Wait for each GX10 answer instead of running it in the background |
| `MAX_JOBS=1` | Only one background job at a time |
| `ASK_AFTER_READY=off` | Do not open the microphone after "your result is ready" |
| `HUD=off` | No on-screen display. `~/athena-clean/hud.sh on` turns it back on. |
| `SPEAK_REPLIES=off` | Text only |

Athena dispatches up to the lower of `MAX_JOBS` and `GX10_PARALLEL`. Extra jobs wait. Leave the default at one unless the server supports more. For a two-slot experiment, use the optional drop-in on an idle server, verify simultaneous output streams, then set `GX10_PARALLEL=2` on the Mac. Restore the Mac limit to one before undoing the drop-in. Back up any existing overrides first.

Short questions can pass a waiting job twice. After 30 seconds, older work takes priority at the next opening. Running jobs keep their slots. With saving enabled, Athena can recover recent job status after a restart. An interrupted request must be submitted again.

## 9. Voice, wake word, and the display

Use Pause and Resume for an active Hermes afplay reply. They rely on the player handle provided by Hermes and are unavailable on other players. The player timeout still applies. Interrupt cuts playback. Stop ends the conversation while jobs continue. Mute silences Athena for the session until Unmute. It leaves microphone settings alone.

During speech try “Athena, pause”, “Athena, continue”, “Athena, stop talking” or “Athena, stand by”. Use the on-screen controls if room echo masks a command. The assistant can mishear speech, including negation. Test in private before reading sensitive information aloud.

The wake phrase in the example settings is `hey athena`. Speech-to-text often spells the name strangely: Astina, Tina, Dina, and similar. The matcher accepts those near the start of a short phrase. That is a hearing problem, not a second name.

In the notes, Whisper matched "Hey Athena" on 18 of 20 test clips. The older built-in engine matched 8 of 20. Those clips are not in this repository.

Change the voice without restarting:

```bash
~/athena-clean/voices.sh list
~/athena-clean/voices.sh preview bf_emma
~/athena-clean/voices.sh set bf_emma
~/athena-clean/voices.sh set af_heart 1.0
```

The first letter is accent (`a` American, `b` British). The second is `f` or `m`. Speed `1.0` is normal.

Preview the display:

```bash
~/athena-clean/hud.sh demo
```

Press Esc to hide it. "Bye Athena" ends the conversation and hides it. "Athena, stop" cuts off playback and she listens.

Which microphone she uses:

```bash
~/athena-clean/mic-check.sh
```

The optional `~/athena-clean/debug/miccheck.command` shows audio levels without saving audio or transcripts.

## 10. Turn pieces off

- Background jobs: `BACKGROUND=off` in `~/athena-clean/athena.conf`.
- The GX10: [mac-only-mode.md](mac-only-mode.md).
- To stop routing, use `MAC_ONLY=on` and `GX10=off`. Leave the router installed for tool blocking.
- The cable link on the GX10: `systemctl --user disable --now athena-ollama-link`.
- Login start on the Mac: `~/athena-clean/autostart.sh off`.
- Athena herself: `~/athena-clean/stop.sh`. Add `--keep-model` if you want Ollama left running.

## 11. Optional tests

`optional-tests/` holds older checks. They are separate from installation and health checks. GitHub tests the synthetic benchmark with simulated inputs. Several of them play sound through the speakers or expect recordings that are not in this repository. Read `optional-tests/README.md` before you run any of them. They will not pass on a fresh checkout.

## 12. If something is wrong

Run `bash scripts/doctor.sh` and read the FAIL lines. They name the next command.

- **The Mac cannot reach the GX10.** Cable plugged into the wired ports, addresses match `athena.conf`, and on the GX10 `systemctl --user status athena-ollama-link` is running. `bash scripts/install-gx10.sh` again is safe.
- **A model is missing.** Run the install script for that machine again. It downloads only what is missing.
- **She does not hear you.** `~/athena-clean/mic-check.sh`. Confirm the default input in System Settings. macOS must allow Terminal to use the microphone.
- **She hears you and says nothing.** Check `SPEAK_REPLIES=on`, and that `~/athena-clean/logs/kokoro.log` is not full of errors. `~/athena-clean/voices.sh current` shows the voice.
- **A heavy question stayed on the Mac.** Check the cable with `bash scripts/doctor.sh` and check the routing switches.
- **Login start did nothing.** She starts when you log in, not before. `~/athena-clean/autostart.sh on` reloads it. You can always run `~/athena-clean/start.sh` yourself.
