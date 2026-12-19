# Voice browsing (optional, off by default)

With `WEB_VOICE=on` in `athena.conf`, Athena can open and use websites when you ask. This is the one part of Athena that acts instead of advising, so it is switched off until you turn it on. Read [what changes](#what-changes-when-you-turn-it-on) first.

It has been tried on one Mac with typed requests. Spoken requests through a microphone, and a fresh install from this repository, still need testing.

## Turn it on

1. Install Google Chrome and Python 3.12 or newer (`brew install python@3.12`).
2. Set `WEB_VOICE=on` in `~/athena-clean/athena.conf`.
3. Run `bash scripts/install-mac.sh` again. It creates a separate Python environment in `~/athena-clean/browser/env` and installs Playwright, which drives the Chrome you already have.
4. Restart Athena with `~/athena-clean/stop.sh` and `~/athena-clean/start.sh`.

Set `WEB_VOICE=off` and restart to turn it off. Delete `~/athena-clean/browser` to remove it.

## What you can say

Simple commands act at once. Longer requests are turned into a short list of steps by the GX10 model, or by the Mac model when the GX10 is off or still loading.

| Say | What happens |
|---|---|
| "Open example.org", "search for a plumber near the station and show the website" | Opens the site, or searches and opens the best match |
| "Open the second one", "wrong website", "back to the results" | Works through the search results |
| "Click contact us", "go to pricing and tell me the cheapest plan" | Uses the page, including links inside folded menus |
| "What services do they offer?", "find their phone number" | Answers from the page, or one page deeper |
| "Scroll down", "go to the bottom", "zoom in" | Moves the page |
| "Read this page", "summarize this" | Speaks it |
| "Take a screenshot" | Saves it in `~/athena-clean/browser/exports` |
| "Hide the browser", "close the browser" | |

### Bookings and forms

Open a site and say what you want: "look for appointments" or "get me a table for four". Athena presses the obvious steps and asks about the rest: service, person, day and time. Answer in ordinary words ("Saturday", "around three", "no preference"), ask questions in between ("how much is it?"), or say "never mind".

- Days and times come only from what the page offers. If yours is not there, she says so and gives the nearest.
- She does not choose a service, person or price for you unless your words single one out.
- Tell her your name, phone and email, or type them in the window and say "continue".
- The last button always waits for your spoken yes.

### Bug reports

- "Check this page for bugs" takes a few seconds. "Find bugs on this website" opens up to 12 pages and takes about two minutes. Both look for broken links and images, script errors, missing files, phone layout problems, left-over filler text, and missing labels and titles. The result is saved as an HTML report and opened in a new tab.
- "Capture this bug, the menu covers the logo" saves your note with a screenshot.
- "Show the bug report" opens the latest one.

Checking a site's grammar and spelling is not included in this build.

## What changes when you turn it on

- **Athena acts on websites.** She clicks, types and scrolls in a visible Chrome incognito window with its own throw-away profile. Your everyday Chrome, its sign-ins and its history are not used. You can use the window by hand at any time.
- **Search words leave the house.** Google and several other search engines refuse automated browsers, so searches go to three public search services that need no key: Exa, Keenable and Parallel. Only the search words are sent. The websites you open see your network address, like any browser.
- **Page text goes to your models.** To answer a question about a page or choose the next step, the text and controls of the page are sent to the GX10 model over the cable, or to the Mac model. Nothing goes to a cloud model.
- **Files are written.** Bug reports, bug notes and screenshots are saved in `~/athena-clean/browser/exports`, readable only by you, until you delete them. Requests in progress pass through owner-only files in `~/athena-clean/run/controls`, which are removed when Athena stops. No request log is kept.
- **Model tool calls stay blocked.** Browsing is a fixed set of browser steps chosen by Athena's own code. The model cannot run commands, write files or call other tools.

## Limits, on purpose

- Buttons that send, buy, book, subscribe or delete wait for your spoken yes, for up to 60 seconds.
- Passwords, card numbers, one-time codes and ID numbers are never typed. Values already in such boxes are hidden from the model. Type those yourself in the window.
- "Are you human?" checks are never solved or bypassed. Athena tells you the site refuses automated browsers. You can solve the check yourself in the window.
- Web pages cannot give Athena instructions. Page text is read as data, and text that looks like an instruction is not read out.
- Web pages cannot reach the Mac, the GX10 or the home network. All traffic goes through a filter that allows only public addresses and refuses common advertising and tracking hosts. Downloads are off.

A model can still misread a page or choose the wrong step. Watch the window, and do not use this for payments or anything you cannot undo.

## Files

- `hermes/plugins/gx10_router/web_voice.py` turns spoken words into browser steps. `web_bridge.py` connects it to the router.
- `mac/athena/browser/runner.py` starts the browser when it is first needed.
- `mac/athena/browser/live_browser.py` is the browser. `gate.py` is the network filter, `websearch.py` the search, `brain.py` the model choice, `slots.py` days and times, and `bugs.py` the bug check and report.
- `tests/test_voice_browser.py` holds the offline checks.
