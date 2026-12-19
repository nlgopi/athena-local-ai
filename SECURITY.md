# Security and privacy

Athena is an experimental voice assistant for a dedicated Mac user and an optional directly connected GX10. Review this build in a separate account before giving it access to a microphone. Do not run it as an administrator or connect it to email, payment accounts or private documents.

## What a request can do

The launcher selects the Hermes clarify toolset. The router also blocks model tool calls, including file, shell and delegation tools. The GX10 receives only the current request and a fixed instruction. Its reply is treated as text. Voice commands cannot approve a generated plan. To view a saved answer, run `~/athena-clean/jobs.sh show 1` with the relevant job number.

These protections depend on Hermes loading the expected plugins and honoring its tool settings. They do not sandbox Hermes, other plugins, the terminal or the operating system. Test the tool guard after upgrading Hermes. A recording or another person can trigger the wake word. A model can still give unsafe advice or repeat private information. Review generated instructions before acting on them.

## Optional voice browsing

Voice browsing is off by default. With `WEB_VOICE=on` Athena acts on websites, which the rest of this build never does. Model tool calls stay blocked. The browser runs a fixed set of steps chosen by Athena's code in a throw-away Chrome incognito profile. Traffic passes through a filter that allows only public addresses, so a web page cannot reach the Mac, the GX10 or the home network. Downloads are off.

Search words are sent to public search services, and page text is sent to your own models. Buttons that send, buy, book or delete wait for a spoken yes. Passwords, card numbers and one-time codes are never typed. Human checks are never bypassed. Page text is treated as data. These guards reduce risk and cannot remove it. A model can misread a page, and a recording or another person can trigger the wake word. Do not use voice browsing for payments or accounts you cannot afford to have changed. Reports and screenshots stay in `~/athena-clean/browser/exports` until you delete them. See [voice browsing](docs/voice-browser.md).

## What stays on disk

- The Athena listener and router omit transcript debug logs. Temporary voice files may exist during processing. A crash can leave files behind. The microphone level check uses memory only. The optional wake benchmark works with synthetic speech in memory and never opens a microphone. Other live voice tests can still trigger the listener.
- Background jobs and saving are off by default. With both `BACKGROUND=on` and `SAVE_RESULTS=on`, answers are written as owner-only text in `~/athena-clean/results`. An answer can quote the original question. The worker checks at startup and hourly for its own files older than 24 hours. Stopped machines retain files until the worker runs again. Turning saving off stops new writes.
- Local Hermes sessions, third-party service logs, terminal scrollback, backups and optional audio tests have separate retention. Disabling Athena logging does not erase these. Never share runtime folders or raw debug output. Use the separate profile under `~/athena-clean/hermes`.
- Keep real settings outside version control. Restart after changes. Use a dedicated, trusted cable only. Ollama traffic on the cable is plaintext and has no user authentication. The relay limits the source address to the configured Mac. Never expose it to a shared network or the internet.

## Before release

Run `python3 -B -m unittest discover -s tests -v` and the checks in `.github/workflows/checks.yml`. Test a fresh install in isolation. Verify the active tool list, that requests for system actions produce text only, that Mac-only mode works with the cable removed, and that no transcripts appear in Athena's state files. Review third-party downloads and model licenses separately.

Report problems privately to the repository owner through GitHub private vulnerability reporting if enabled. Otherwise contact the maintainer privately. Include the version, expected behavior and a sanitized example. Keep credentials and real conversations out of public issues.
