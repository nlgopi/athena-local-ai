# Mac-only mode

You can run Athena on the Mac mini alone. Unplug the GX10, leave it switched off, or never buy one. The wake word, the voice, the on-screen display, and Hermes all stay on the Mac.

It is slower, and the models that fit comfortably are smaller.

## What "smaller" means

On a Mac with 24 to 48 GB of memory, a comfortable size is roughly a 4B to 14B model. That leaves room for macOS, the voice, and the display.

This Mac mini has 48 GB. Two models are installed:

- `qwen3.5:4b-q8_0`, about 5.2 GB. This is the small model that normally decides the route. A routing decision in the notes took about half a second (0.48 to 0.52 seconds).
- `qwen3.6:35b-a3b`, about 23 GB. This is a mixture-of-experts model, not a dense 35B model, which is why it fits. The notes record about 21 seconds for the first answer while this model loads.

The 23 GB model is usable on this 48 GB Mac. It is still the slow path. On the GX10 the same model family was much faster (about 87 tokens per second on setup day, median 95.8). Those numbers are in [hardware-facts.md](hardware-facts.md). They were not re-measured here.

The coder model `qwen3-coder:30b` lives on the GX10 only. Mac-only mode does not have it unless you download a model that fits and set `MAC_MODEL` to that name.

## Turn routing off

**First install?** Follow [the Mac-only first-run steps](first-model.md) to create the file before downloading models. The steps below also apply to an existing installation.

Edit `~/athena-clean/athena.conf`. Set both of these lines:

```
MAC_ONLY=on
GX10=off
```

Save the file. The router reads it on every request. You do not need to reinstall, and you do not need to restart, for this part to take effect. New requests stay on the Mac. `bash scripts/doctor.sh` will say that it is not checking the GX10.

Either line is enough for the router. Set both so the file is obvious the next time you open it.

## Point Hermes at the Mac as well

Hermes has a second path for helper tasks. It is called delegation, and it lives in `~/athena-clean/hermes/config.yaml`, not in `athena.conf`. If you only change `athena.conf`, those helpers can still try the GX10.

Set delegation to the Mac's own Ollama. Use your `OLLAMA_PORT` if you changed it (the example is 11434), and use your `MAC_MODEL` if you changed it:

```yaml
delegation:
  base_url: "http://127.0.0.1:11434/v1"
  api_key: "ollama"
  model: "qwen3.6:35b-a3b"
  api_mode: "chat_completions"
```

The value `ollama` is a dummy. Ollama does not check it. Then restart Athena so Hermes reads the file again:

```bash
~/athena-clean/stop.sh
~/athena-clean/start.sh
```

The install script will write these lines for you if `MAC_ONLY=on` is already set in `athena.conf` when you run it. Running `bash scripts/install-mac.sh` again is safe: it does not overwrite `athena.conf`.

## Turn the GX10 back on

In `~/athena-clean/athena.conf`:

```
MAC_ONLY=off
GX10=on
```

In `~/athena-clean/hermes/config.yaml`, point delegation at the cable address and the GX10 model. The example values are below. Use `GX10_HOST`, `GX10_PORT`, and `GX10_MODEL` from your settings if you changed them:

```yaml
delegation:
  base_url: "http://192.168.246.2:11434/v1"
  api_key: "ollama"
  model: "qwen3.6:35b-a3b"
  api_mode: "chat_completions"
```

Restart Athena with `stop.sh` and `start.sh`. Or run `bash scripts/install-mac.sh` again after saving `athena.conf`, and it will apply the Hermes lines from that file.

## What you still have

- "Hey Athena", spoken replies, and the on-screen display
- Answers from the Mac's model
- Text and voice answers without tool execution

## What you do not have

- The fast GX10 answers
- Background jobs that run on the GX10
- The coder model, unless you install a model that fits on the Mac and select it with `MAC_MODEL`
