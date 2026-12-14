# Mac mini

These files are copied to `~/athena-clean` by `scripts/install-mac.sh`.

- `athena/start.sh` and `athena/stop.sh` start and stop Athena.
- `athena/athena.conf` is created on the Mac from `athena.conf.example`. It is not in git.
- `athena/lib/load-conf.sh` is how every shell script reads that file.
- `athena/kokoro_server.py` is the voice. Voice and speed come from `athena.conf`.
- `athena/hud/` is the on-screen display.
- `athena/bin/athena-tts` is what Hermes calls to speak.
- `launchd/com.example.athena.plist` is a template. `autostart.sh on` writes the real login file for you.

Day-to-day use is in the [setup guide](../docs/setup-guide.md).
