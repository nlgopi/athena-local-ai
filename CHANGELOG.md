# Athena changelog

## Unreleased

- Add Pause, Resume, Mute, Interrupt and Stop to the voice display. Keep playback controls separate from job cancellation.
- Read a numbered saved answer or the most recently completed report. Reject ambiguous requests, expired files and unsafe paths.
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
