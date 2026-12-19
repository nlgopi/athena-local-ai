# Athena changelog

## Unreleased

- Add optional voice browsing, off by default (`WEB_VOICE=on`). Athena can open and use websites in a separate Chrome incognito window, help with bookings one question at a time, and save bug reports as HTML. Search words go to public search services. Anything that sends, books or buys waits for a spoken yes. Tried on one Mac with typed requests. Microphone use and a fresh install still need testing. See docs/voice-browser.md.
- Queue work within the configured server capacity. Give short questions priority while protecting older jobs. Show queue position and distinguish startup from generation.
- Mark unfinished work interrupted after a restart. Never replay a prompt automatically.
- Add local Git hooks and CI checks for private files, identifiers and unsafe metadata.

## v0.1.0 · Foundation · 2026-12-15

Experimental prerelease. The initial baseline passed 28 offline tests and secret scanning. Hardware installation and live microphone validation remain open.

### Added

- The job display keeps active jobs visible. You can hide a finished card, clear finished cards together, and restore them. Hiding a card leaves the saved result alone. #4
- Voice commands preserve the spoken request and require an explicit job selection when needed. #3
- A first-model guide helps Mac users try local inference before setting up voice. #2

### Privacy

- The wake benchmark uses synthetic speech. #2
- The public build provides advice only. Saving results is off by default. #1
