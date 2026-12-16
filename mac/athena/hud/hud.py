#!/usr/bin/env python3
"""Athena full-screen visual (JARVIS style). Hidden while idle; appears and wakes the
display when Athena is listening, thinking or speaking. Run with --demo to preview.
Safety rules (v2): it hides when Athena's state file stops updating for 5 s (crash/hang),
when Athena's process is gone, when Esc is pressed (also ends the conversation), and after
3 minutes on screen in any case. After Esc it stays hidden until Athena is next woken."""
import json, os, subprocess, sys, threading, time
from pathlib import Path
import webview

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.expanduser("~/athena-clean/run/state.json")
DISMISS = os.path.expanduser("~/athena-clean/run/dismiss")
STATUS = os.path.expanduser("~/athena-clean/run/status.json")   # gx10_router job status
JOBS = os.path.expanduser("~/athena-clean/run/jobs.json")       # gx10_router background job list
DEMO = "--demo" in sys.argv
STALE_S, MAX_SHOW_S = 5, 180
_demo_state = {"s": "listening"}
_esc = {"session": None}


def _alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except Exception:
        return False


def _read():
    if DEMO:
        return {"state": _demo_state["s"], "session": 0}
    try:
        d = json.load(open(STATE))
        if time.time() - d.get("ts", 0) > STALE_S or not _alive(d.get("pid", 0)):
            return {"state": "idle", "session": d.get("session")}
        return {"state": d.get("state", "idle"), "session": d.get("session"),
                "muted": bool(d.get("muted")), "paused": bool(d.get("paused")),
                "can_pause": bool(d.get("can_pause"))}
    except Exception:
        return {"state": "idle", "session": None}


def _job():
    """Active GX10 job for the status line, or None."""
    try:
        j = json.load(open(STATUS))
        if j.get("stage") in ("thinking", "writing", "mac") and time.time() - j.get("ts", 0) < 120 \
                and time.time() - j.get("started", 0) < 600:
            return {k: j.get(k) for k in ("route", "stage", "title", "eta", "started", "chars", "bg", "queued")}
    except Exception:
        pass
    return None


def _jobs():
    """Compact background job list for the HUD: live jobs plus ones finished in the last 10 minutes."""
    try:
        with open(JOBS) as f:
            d = json.load(f)
        now, out = time.time(), []
        for j in d.get("jobs", []):
            st = j.get("state")
            if st in ("queued", "running", "ready", "to_build", "building") or \
                    (st in ("done", "cancelled", "failed", "interrupted") and now - (j.get("finished") or 0) < 600):
                # The visual only needs status metadata, never saved paths or answers.
                out.append({k: j.get(k) for k in
                            ("n", "created", "state", "started", "eta", "model", "cancelling", "position", "first_chunk")})
        return sorted(out, key=lambda x: ({"running": 0, "queued": 1}.get(x["state"], 2), x.get("position") or 0, -x["n"]))
    except Exception:
        return []


class Api:
    def get_state(self):
        d = _read()
        if _esc["session"] is not None and d.get("session") == _esc["session"]:
            return {"state": "idle"}
        vis = d["state"] != "idle"
        return {**d, "job": _job() if vis else None, "jobs": _jobs() if vis else []}

    def playback(self, action):
        if DEMO or action not in ("pause", "resume", "mute", "unmute", "interrupt", "stop"):
            return False
        d = _read()
        if d["state"] == "idle" or type(d.get("session")) is not int:
            return False
        folder = Path(STATE).parent / "playback"
        if folder.is_symlink():
            return False
        folder.mkdir(mode=0o700, exist_ok=True)
        (folder / f"{time.time_ns()}-{d['session']}-{action}.cmd").touch(mode=0o600, exist_ok=False)
        return True

    def dismiss(self):
        _esc["session"] = _read().get("session")
        try:
            open(DISMISS, "w").write(str(time.time()))   # tells Athena to end the conversation
        except OSError:
            pass
        threading.Thread(target=lambda: win.hide(), daemon=True).start()


api = Api()


def wake_display():
    try:
        subprocess.Popen(["caffeinate", "-u", "-t", "5"])
    except Exception:
        pass


def controller(window):
    if DEMO:
        def cycle():
            for s in ["listening", "thinking", "speaking", "listening", "thinking", "speaking", "idle"]:
                _demo_state["s"] = s
                time.sleep(4)
        threading.Thread(target=cycle, daemon=True).start()
    shown, idle_since, last_wake, shown_at, timed_out = False, time.time(), 0.0, 0.0, False
    while True:
        try:
            s = api.get_state()["state"]
        except Exception:
            s = "idle"
        now = time.time()
        if s == "idle":
            idle_since = idle_since or now
            if now - idle_since > 2.5:
                timed_out = False
                if shown:
                    window.hide()
                    shown = False
                    if DEMO:
                        window.destroy()
                        return
        else:
            idle_since = None
            if shown and now - shown_at > MAX_SHOW_S:
                window.hide()
                shown, timed_out = False, True
            if not shown and not timed_out:
                window.show()
                shown, shown_at = True, now
            if shown and now - last_wake > 4:
                wake_display()
                last_wake = now
        time.sleep(0.15)


if __name__ == "__main__":
    scr = webview.screens[0]
    kw = dict(js_api=api, width=scr.width, height=scr.height, x=0, y=0, frameless=True,
              on_top=True, hidden=True, background_color="#000000", easy_drag=False)
    try:
        win = webview.create_window("Athena", os.path.join(HERE, "hud.html"), focus=False, **kw)
    except TypeError:
        win = webview.create_window("Athena", os.path.join(HERE, "hud.html"), **kw)
    webview.start(controller, win)
