"""Optional voice browsing. Off unless WEB_VOICE=on in athena.conf.

web_voice.py turns a spoken request into browser steps. This file gives it the few things it needs from the
router and passes the steps to the browser runner (mac/athena/browser/runner.py) through owner-only files in
run/controls. Nothing here is a model tool call: the advice-only tool guard stays in place.
The request text is not logged."""
import importlib.util, json, os, re, sys, tempfile, time
from pathlib import Path

_HOME = Path(os.environ.get("ATHENA_HOME") or Path.home() / "athena-clean")
_BUS = _HOME / "run" / "controls"
_NEVER = re.compile(r"(?!)")
_GREET = re.compile(r"^\W*(?:(?:hi|hello|hey|yo|good\s+(?:morning|afternoon|evening|night)|thanks?|thank\s+you|"
                    r"how\s+are\s+you|what\s*'?s\s+up|are\s+you\s+there|athena)\b\W*)+$", re.I)
_UNAVAILABLE = "Checking a site's writing is not part of this build. I can test the page for bugs instead."


def _put(key, **fields):
    _BUS.mkdir(exist_ok=True, parents=True, mode=0o700)
    with tempfile.NamedTemporaryFile(mode="w", dir=_BUS, delete=False) as tmp:
        json.dump(dict(fields, ts=time.time()), tmp)
    os.replace(tmp.name, _BUS / (key + ".json"))


def _get(key):
    try:
        return json.loads((_BUS / (key + ".json")).read_text())
    except (OSError, ValueError):
        return {}


def _send(channel, cmd, **args):
    _put(f"{channel}-{time.time_ns()}-{os.getpid()}", cmd=cmd, **args)


class _Router:
    """What web_voice.py expects from the router. Features this build lacks answer with a plain sentence."""

    def __init__(self, router):
        self._conf = router._conf
        self._BYE = router._BYE
        self._JLOCK = router._JLOCK
        self._JOBS = router._JOBS
        self._ANNOUNCE = router._ANNOUNCE
        self._GREET = _GREET
        self._APPT = _NEVER
        self._RESEARCH = _HOME / "browser"
        self._PY = _HOME / "browser" / "env" / "bin" / "python"
        self._send, self._get = _send, _get

    def _log(self, *_):
        return None

    def _command(self, *_):
        return None

    def _site_loop(self, *_):
        return None

    def _flow_recent(self, *_):
        return {}

    def _flow_start(self, *_, **__):
        return _UNAVAILABLE

    def _format_label(self, *_):
        return "a report"

    def _review_source(self, *_):
        return None

    def _export_review(self, *_):
        return None

    def allowed(self, url):
        return str(url).startswith("https://")


def enabled(router):
    return router._conf("WEB_VOICE", "off") == "on"


def turn(router, text, key="voice"):
    """A reply for the router to speak, or None when browsing is off or the request is not about the web."""
    if not enabled(router):
        return None
    name = "athena_web_voice"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name("web_voice.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.modules[name] = mod
    return sys.modules[name].turn(_Router(router), text, key)
