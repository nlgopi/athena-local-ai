"""Starts Athena's browser when a spoken request needs it and passes messages both ways.

The router writes requests into run/controls. This program starts live_browser.py in a visible, throw-away Chrome
incognito window on the first request, forwards each request, and writes back what the browser says happened.
It keeps no log. The files in run/controls are owner-only and are removed when this program stops."""
import json, os, signal, subprocess, sys, tempfile, threading, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUS = Path(os.environ.get("ATHENA_HOME") or Path.home() / "athena-clean") / "run" / "controls"
ALLOWED = set("task close show hide go search back forward refresh".split())
lock = threading.Lock()
proc = None
state = {"visible": False}
published = 0.0


def put(key, **fields):
    BUS.mkdir(exist_ok=True, parents=True, mode=0o700)
    with tempfile.NamedTemporaryFile(mode="w", dir=BUS, delete=False) as tmp:
        json.dump(dict(fields, ts=time.time()), tmp)
    os.replace(tmp.name, BUS / (key + ".json"))


def drain():
    for path in sorted(BUS.glob("viewport-*.json")):
        try:
            item = json.loads(path.read_text())
            path.unlink()
            if 0 <= time.time() - item["ts"] < 8:
                yield item
        except (OSError, ValueError, KeyError, TypeError):
            continue


def publish():
    global published
    s = state
    put("viewstate", visible=bool(s.get("visible")), hidden=bool(not s.get("visible") and proc), url=s.get("url", ""),
        busy=s.get("busy", False), retry=s.get("retry", False), title=s.get("title", ""), query=s.get("query", ""),
        confirm=s.get("confirm", ""), site=s.get("site", ""), guide=bool(s.get("guide")), asked=bool(s.get("asked")),
        msg=s.get("msg", ""))
    published = time.time()


def read(p):
    global proc, state
    try:
        for raw in p.stdout:
            msg = json.loads(raw)
            with lock:
                if p is not proc:
                    break
                if "task" in msg:
                    put("task-result", id=msg["task"], ok=msg["ok"], say=msg["say"][:900], url=msg["url"], title=msg["title"])
                elif "state" in msg:
                    state = msg["state"]
                    publish()
    except (OSError, ValueError, KeyError):
        pass
    finally:
        with lock:
            if p is proc:
                proc = None
                state = {"visible": False}
                publish()


def command(cmd, arg="", new=False):
    global proc, state
    if cmd not in ALLOWED or len(json.dumps(arg)) > 6000:
        return
    with lock:
        if cmd == "close":
            p, proc = proc, None
            state = {"visible": False}
            publish()
            if p:
                try:
                    p.stdin.close()
                    p.wait(timeout=4)
                except (OSError, subprocess.TimeoutExpired):
                    p.terminate()
            return
        if not proc:
            if cmd == "hide":
                return
            state = dict(window=True, visible=True, msg="Starting private browser…", busy=True)
            publish()
            try:
                proc = subprocess.Popen(
                    [sys.executable, "-E", "-s", "-B", "-u", str(HERE / "live_browser.py"), "--window"], cwd=HERE,
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True,
                    env={k: os.environ[k] for k in ("HOME", "TMPDIR", "PATH", "LANG", "ATHENA_HOME") if k in os.environ})
            except OSError:
                state = {"visible": False}
                publish()
                return
            threading.Thread(target=read, args=(proc,), daemon=True).start()
        try:
            proc.stdin.write((json.dumps(dict(cmd=cmd, arg=arg, new=bool(new))) + "\n").encode())
            proc.stdin.flush()
        except OSError:
            pass


def clean(*_):
    command("close")
    for path in BUS.glob("*.json"):
        try:
            path.unlink()
        except OSError:
            pass
    sys.exit(0)


def main():
    signal.signal(signal.SIGTERM, clean)
    signal.signal(signal.SIGINT, clean)
    BUS.mkdir(exist_ok=True, parents=True, mode=0o700)
    publish()
    while True:
        for req in drain():
            command(req.get("cmd", ""), req.get("arg", ""), req.get("new", False))
        if proc and time.time() - published > 4:
            publish()
        time.sleep(0.04)


if __name__ == "__main__":
    main()
