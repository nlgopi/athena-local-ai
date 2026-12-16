"""Route questions to local models. Responses are display data only."""
from pathlib import Path
import ipaddress
import stat
import tempfile
import json, os, re, socket, sys, threading, time, urllib.request

# Defaults match athena.conf.example. Live values are read on each request.
_DEFAULT_GX_PORT = 11434
_DEFAULT_GX_MODEL = "qwen3.6:35b-a3b"
_DEFAULT_JUDGE_MODEL = "qwen3.5:4b-q8_0"
JUDGE_TIMEOUT = 2.0
GX_TIMEOUT = 270                          # plugins.hook_callback_timeout in config.yaml is 300
LONG_CHARS = 600
_CONF = os.path.expanduser("~/athena-clean/athena.conf")
_STATUS = os.path.expanduser("~/athena-clean/run/status.json")   # read by the HUD and athena_hud (spoken ETA)
_CANCEL = os.path.expanduser("~/athena-clean/run/cancel")
_SIZE_X = {"small": 0.6, "medium": 1.0, "large": 1.8}
_RESULTS = os.path.expanduser("~/athena-clean/results")         # full text of every background GX10 answer
_ANNOUNCE = os.path.expanduser("~/athena-clean/run/announce.jsonl")  # finished jobs; athena_hud speaks + prints them
_STATUSQ = re.compile(r"\b(?:what(?:'s| is| are)?\s+(?:are\s+)?you\s+(?:working\s+on|doing|busy\s+with)|what(?:'s| is)\s+(?:the\s+)?(?:status|progress)|how(?:'s| is)\s+(?:it|that|the\s+(?:job|task|script|work))\s+(?:going|coming)|are\s+you\s+(?:done|finished)|is\s+it\s+(?:ready|done|finished)|have\s+you\s+finished|any\s+(?:news|progress))\b", re.I)
_CANCELQ = re.compile(r"^\W*(?:athena[\s,]*)?(?:(?:cancel|abort)(?:\s+(?:it|that|this|the\s+(?:job|task|gx\s*10\s+job)|everything|all|all\s+jobs))?|stop\s+(?:it|that|the\s+(?:job|task)|working(?:\s+on\s+(?:it|that))?|everything))(?:[\s,]*athena)?\W*$", re.I)

# ---- overrides and fallback keyword rules -------------------------------------------------
_EXPLICIT = re.compile(r"\b(?:g\s*\.?\s*x|jx|gx|g\s+ex)\s*-?\s*(?:10|ten)\b|\bthe\s+spark\b|\bbig(?:ger)?\s+(?:model|computer|machine|brain)\b|\bthink\s+(?:hard|deeply|carefully)\b|\bdeep\s+think", re.I)
_NOGX = re.compile(r"\b(?:locally|(?:only\s+on|on\s+(?:the|this)\s+mac\s+only)|(?:don'?t|do\s+not|without)\s+(?:use\s+|using\s+)?(?:the\s+)?(?:g\s*x|gx)\s*(?:10|ten))\b", re.I)
_VERB = re.compile(r"\b(?:write|create|build|make|generate|draft|implement|code|program|develop|design|refactor|debug|fix|review|analy[sz]e|summari[sz]e|compare|research|plan|explain|translate|optimi[sz]e|convert)\b", re.I)
_NOUN = re.compile(r"\b(?:code|script|program|function|class|app|application|website|api|sql|query|regex|python|javascript|bash|shell|swift|algorithm|bug|error|stack\s*trace|report|essay|article|document|paper|proposal|plan|itinerary|spreadsheet|analysis|summary|tutorial|guide|outline|strategy|architecture)\b", re.I)
_STRONG = re.compile(r"\b(?:analy[sz]e|analysis|refactor|debug|in\s+detail|step[\s-]+by[\s-]+step|detailed|thorough(?:ly)?|comprehensive|essay|report)\b", re.I)
_MAC = re.compile(r"\b(?:save|saved|store|install|run|execute|delete|remove|move|rename|organi[sz]e|open|launch|show\s+me|chrome|safari|in\s+(?:the|my)\s+browser|set\s+(?:it\s+)?up|schedule|put\s+it|write\s+it\s+to|my\s+mac|this\s+mac|screenshot|download)\b", re.I)
_BYE = re.compile(r"^\W*(?:(?:bye|good\s*bye|goodbye|bye[\s-]*bye)\b|(?:\w+[\s,]+)?\w*(?:asina|assina|athena|astina|asena|tina|tiva)\W*$)", re.I)

# ---- prompts --------------------------------------------------------------------------------
_JUDGE_SYS = """You route requests for Athena, a voice assistant on a Mac mini. Pick ONE route:
LOCAL = quick or simple: chit-chat, greetings, time/date, weather, simple facts, short definitions, one-line answers, unit conversions, jokes, short stories or poems, controlling or doing simple things on the Mac (open an app, set volume, list or move a few files, run a simple command), short follow-ups.
GX10 = heavy thinking or writing with NO action needed on the Mac: write or review code, debug, multi-step plans or itineraries, detailed analysis or comparisons, long explanations, reports, essays, research-style answers, math proofs.
MAC_GX10 = the request EXPLICITLY asks to save, create a file, install, schedule, set up, or change things on the Mac AND needs heavy thinking or writing first (e.g. write a full script and save it or set it up, draft a long document into a file, plan and then reorganise files). Writing code without being asked to save or run it is GX10, not MAC_GX10. If the request asks to open it, launch it, show it to the user, or view it in Chrome/Safari/the browser after making something, it is MAC_GX10.
Saving, opening or reusing something Athena ALREADY wrote ("now save it", "save that as x.js", "open the script you made") is LOCAL.
Explaining how everyday things work in a few sentences is LOCAL; only long or deep explanations are GX10.
size = how long the answer or work is: small (a few lines), medium (a page or one script), large (several pages, a whole site or app).
title = what is being made, 2-4 words, e.g. "palindrome Python function", "Japan trip plan".
Answer with JSON only: {"route": "...", "reason": "<max 6 words>", "size": "small|medium|large", "title": "<2-4 words>"}"""
_JUDGE_FORMAT = {"type": "object", "required": ["route", "reason", "size", "title"], "properties": {
    "route": {"type": "string", "enum": ["LOCAL", "GX10", "MAC_GX10"]}, "reason": {"type": "string"},
    "size": {"type": "string", "enum": ["small", "medium", "large"]}, "title": {"type": "string"}}}

_ANSWER_SYS = (
    "You are Athena, the user's personal home assistant. You are running on the ASUS GX10, the faster computer, "
    "because this request is heavy work. Your reply may be read aloud, so START with one to three plain "
    "sentences summarising the answer, with no markdown. Then give the full answer. Put any code in fenced "
    "code blocks. You cannot see or act on the user's Mac from here, so never claim you ran, saved or opened "
    "anything. Be accurate; double-check code before answering."
)
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


# The direct link must never go through a system proxy or follow redirects.
_http = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def _block_tools(**kwargs):
    return {"action": "block", "message": "Athena is advice-only. Tool calls are disabled."}


def _plain(text):
    return "".join(c for c in text if c.isprintable() or c in "\n\t")


def _expire_results():
    root = Path(_RESULTS)
    if root.is_symlink():
        return
    cutoff = time.time() - 86400
    for path in root.glob("athena-job-*.txt"):
        try:
            if not path.is_symlink() and path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink()
        except OSError:
            continue


def _save_answer(answer):
    if _conf("SAVE_RESULTS", "off") != "on":
        return ""
    root = Path(_RESULTS)
    root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink():
        raise ValueError("Invalid results directory")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=root,
                                     prefix="athena-job-", suffix=".txt", delete=False) as f:
        f.write(_plain(answer))
        return f.name


def _conf_raw(key, default):
    """Read one NAME=value from athena.conf. Strips quotes. Does not change case."""
    try:
        with open(_CONF) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, _, v = line.partition("=")
                if k.strip().upper() != key:
                    continue
                v = v.split("#")[0].strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
                    v = v[1:-1]
                return v or default
    except OSError:
        pass
    return default


def _conf(key, default):
    return _conf_raw(key, default).lower()


def _gx():
    """GX10 address, port and model from athena.conf, read on each use."""
    host = _conf_raw("GX10_HOST", "")
    address = ipaddress.IPv4Address(host)
    if not any(address in ipaddress.ip_network(net) for net in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")):
        raise ValueError("GX10 must be on a private network")
    try:
        port = int(_conf_raw("GX10_PORT", str(_DEFAULT_GX_PORT)))
    except ValueError:
        port = _DEFAULT_GX_PORT
    model = _conf_raw("GX10_MODEL", _DEFAULT_GX_MODEL)
    return host, port, model


def _judge_target():
    bind = "127.0.0.1"
    try:
        port = int(_conf_raw("OLLAMA_PORT", "11434"))
    except ValueError:
        port = 11434
    model = _conf_raw("JUDGE_MODEL", _DEFAULT_JUDGE_MODEL)
    return f"http://{bind}:{port}/api/chat", model


def _routing_off():
    """True when Athena should keep every request on the Mac."""
    if _conf("MAC_ONLY", "off") in ("on", "1", "yes", "true"):
        return True
    return _conf("GX10", "on") in ("off", "0", "no", "false")


def _reachable(timeout=0.7):
    try:
        host, port, _model = _gx()
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (ValueError, OSError):
        return False


def classify(text):
    """v2 keyword rules (fallback). Returns (route, reason)."""
    t = (text or "").strip()
    heavy = ""
    if len(t) > LONG_CHARS:
        heavy = f"long request ({len(t)} chars)"
    elif _STRONG.search(t):
        heavy = "analysis/detail keyword"
    elif _VERB.search(t) and _NOUN.search(t):
        heavy = "work verb + heavy noun"
    if not heavy:
        return "LOCAL", "rules: quick request"
    if _MAC.search(t):
        return "MAC_GX10", f"rules: {heavy}, needs the Mac"
    return "GX10", f"rules: {heavy}"


def _prev_user(history):
    for m in reversed(history or []):
        if isinstance(m, dict) and m.get("role") == "user" and isinstance(m.get("content"), str):
            return m["content"][:200]
    return ""


_LAST = {"size": "medium"}


def judge(text, history=None, timeout=JUDGE_TIMEOUT):
    """Ask the small local model. Returns (route, reason)."""
    prev = _prev_user(history)
    user = (f"Previous request (context only): {prev}\n" if prev and prev != text else "") + "Request: " + text[:1500]
    judge_url, judge_model = _judge_target()
    body = json.dumps({"model": judge_model, "think": False, "stream": False, "keep_alive": -1,
                       "format": _JUDGE_FORMAT, "options": {"temperature": 0, "num_ctx": 2048, "num_predict": 64},
                       "messages": [{"role": "system", "content": _JUDGE_SYS}, {"role": "user", "content": user}]}).encode()
    req = urllib.request.Request(judge_url, data=body, headers={"Content-Type": "application/json"})
    with _http.open(req, timeout=timeout) as r:
        d = json.load(r)
    j = json.loads(d["message"]["content"])
    route = str(j.get("route", "")).upper()
    if route not in ("LOCAL", "GX10", "MAC_GX10"):
        raise ValueError(f"bad route {route!r}")
    _LAST["size"] = str(j.get("size", "medium")).lower()
    _LAST["title"] = " ".join(str(j.get("title", "")).split()[:5])[:40]
    return route, "judge: " + str(j.get("reason", ""))[:80] + f" ({_LAST['size']})"


def decide(text, history=None):
    """Returns (route, reason, judge_seconds)."""
    t0 = time.time()
    _LAST["size"], _LAST["title"] = "medium", ""
    if _NOGX.search(text):
        return "LOCAL", "override: asked to stay on the Mac", 0.0
    if _EXPLICIT.search(text):
        return ("MAC_GX10" if _MAC.search(text) else "GX10"), "override: asked for the GX10", 0.0
    if _conf("ROUTER", "model") != "rules":
        try:
            route, why = judge(text, history)
            return route, why, time.time() - t0
        except Exception as e:
            route, why = classify(text)
            return route, f"{why} (judge failed: {type(e).__name__})", time.time() - t0
    route, why = classify(text)
    return route, why, time.time() - t0


def eta(route, size="medium", n=10):
    base = 25.0
    return int(max(10, min(300, round(base * _SIZE_X.get(size, 1.0) / 5) * 5)))


_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def _words(n):
    """15 -> 'fifteen', 65 -> 'sixty five' (spoken clips are cached by their letters, so digits must be words)."""
    if n >= 120:
        m, r = divmod(n, 60)
        return f"{_words(m)} minutes" + (f" and {_words(r)} seconds" if r else "")
    if n < 20:
        return _ONES[n]
    t, o = divmod(n, 10)
    return _TENS[t] + (f" {_ONES[o]}" if o else "")


def _status(**kw):
    try:
        d = {}
        try:
            d = json.loads(Path(_STATUS).read_text())
        except Exception:
            pass
        d.update(kw); d.pop("title", None); d["ts"] = time.time()
        tmp = _STATUS + ".tmp"
        with open(tmp, "w") as f:
            json.dump(d, f)
        os.replace(tmp, _STATUS)
    except OSError:
        pass


def _cancelled(since):
    try:
        return os.path.getmtime(_CANCEL) > since
    except OSError:
        return False


class Cancelled(Exception):
    pass


def _ask_gx10(text, conversation_history, system, started=None, stop=None, show=True, on_first=None):
    """Streams the answer so the HUD can show progress and a cancel can close the connection
    (closing it makes Ollama stop generating)."""
    started = started or time.time()
    # Send only the current turn across the cable.
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": text}]
    _host, _port, model = _gx()
    body = json.dumps({"model": model, "messages": msgs, "stream": True, "keep_alive": "30m"}).encode()
    req = urllib.request.Request(f"http://{_host}:{_port}/api/chat", data=body,
                                 headers={"Content-Type": "application/json"})
    parts, last_ui, stage = [], 0.0, "thinking"
    r = _http.open(req, timeout=60)
    try:
        received = 0
        while True:
            line = r.readline(131073)
            if not line:
                break
            received += len(line)
            if len(line) > 131072 or received > 8388608:
                raise ValueError("Model response too large")
            if (stop.is_set() if stop is not None else _cancelled(started)):
                raise Cancelled()
            if time.time() - started > GX_TIMEOUT:
                raise TimeoutError("GX10 took too long")
            try:
                d = json.loads(line)
            except ValueError:
                continue
            m = d.get("message") or {}
            if on_first is not None:
                on_first(d.get("model"))
                on_first = None
            if m.get("content"):
                parts.append(m["content"]); stage = "writing"
            if show and time.time() - last_ui > 1.0:
                _status(stage=stage, chars=sum(map(len, parts))); last_ui = time.time()
            if d.get("done"):
                break
    finally:
        r.close()
    ans = "".join(parts).strip()
    if not ans:
        raise RuntimeError("empty answer")
    return _plain(ans)


# ---- background GX10 jobs (BACKGROUND=on) -------------------------------------------------
# Jobs are always display-only answers.
_JOBS = []
_JLOCK = threading.Lock()
_WAKE = threading.Event()
_JOBS_FILE = os.path.expanduser("~/athena-clean/run/jobs.json")        # read by the HUD and ~/athena-clean/jobs.sh
_CANCEL_JOB = os.path.expanduser("~/athena-clean/run/cancel_job")      # "N" written by jobs.sh cancel N
_ANNOUNCED = os.path.expanduser("~/athena-clean/run/announced.json")   # athena_hud: which jobs were offered, when
_NEXT = {"n": 0}
_WORKERS = []
_NUMW = {"one": 1, "first": 1, "two": 2, "second": 2, "three": 3, "third": 3, "four": 4, "fourth": 4,
         "five": 5, "fifth": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_JOBNUM = re.compile(r"\b(?:job|number|no\.?|#)\s*(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b|\b(first|second|third|fourth|fifth)\s+(?:one|job)\b", re.I)
_C_READ = re.compile(r"\b(?:read|tell\s+me|say)\b", re.I)
_C_SHOW = re.compile(r"\bshow\b|\bon\s+(?:the\s+)?screen\b|\bdisplay\b", re.I)
_C_OPEN = re.compile(r"\bopen\b|\bterminal\b", re.I)
_C_LATER = re.compile(r"\b(?:later|not\s+now|no\s+thanks?|skip|leave\s+it|nothing|never\s*mind)\b", re.I)
_CANCELN = re.compile(r"\b(?:cancel|stop|abort)\s+(?:the\s+)?(?:job|number|no\.?|#)\s*(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b", re.I)


def _spoken_secs(secs):
    return _words(secs) if secs >= 120 else _words(secs) + " seconds"


def _n_of(tok):
    tok = (tok or "").lower()
    return int(tok) if tok.isdigit() else _NUMW.get(tok)


def _active():
    with _JLOCK:
        return [j for j in _JOBS if j["state"] in ("queued", "running")]


_SAVE_LOCK = threading.Lock()
# Never copy arbitrary server labels or personal model aliases into the status file.
_PUBLIC_TAGS = frozenset({
    "qwen3.6:35b-a3b", "qwen3-coder:30b", "qwen4:35b-a3b",
    "gpt-oss:20b", "gpt-oss:120b", "llama3.1:8b", "gemma3:12b",
})


def _capacity():
    return min(_max_jobs(), _parallel())


def _ordered(waiting, now):
    # A new short turn may move ahead of a long one at most twice.
    queue = sorted(waiting, key=lambda j: j["n"])
    while queue:
        protected = next((j for j in queue if j.get("passed", 0) >= 2
                          or now - j.get("created", now) >= 30), None)
        chosen = protected or next((j for j in queue if j.get("brief")), queue[0])
        queue.remove(chosen)
        for older in queue:
            if older["n"] < chosen["n"]:
                older["passed"] = older.get("passed", 0) + 1
        yield chosen


def _claim():
    with _JLOCK:
        free = _capacity() - sum(j["state"] == "running" for j in _JOBS)
        waiting = (j for j in _JOBS if j["state"] == "queued")
        order = _ordered(waiting, time.time())
        batch = []
        for _ in range(max(0, free)):
            job = next(order, None)
            if job is None:
                break
            job.update(state="running", started=time.time())
            batch.append(job)
        return batch


def _restore_jobs():
    """Recover display metadata only. Never replay a request after restart."""
    if _conf("SAVE_RESULTS", "off") != "on":
        return
    try:
        data = json.loads(Path(_JOBS_FILE).read_text())
    except FileNotFoundError:
        return
    now = time.time()
    restored = []
    last = int(data.get("last_id", 0))
    for row in data["jobs"]:
        n = int(row["n"])
        last = max(last, n)
        state = row["state"]
        finished = row.get("finished") or 0
        if state in ("queued", "running"):
            state = "cancelled" if row.get("cancelling") else "interrupted"
            finished = now
        if state not in ("interrupted", "failed", "cancelled", "ready", "done") or now - finished >= 86400:
            continue
        path = Path(row.get("path") or "")
        valid = (path.parent == Path(_RESULTS) and re.fullmatch(r"athena-job-[a-z0-9_]+[.]txt", path.name)
                 and not path.parent.is_symlink() and not path.is_symlink() and path.is_file())
        if state in ("ready", "done") and not valid:
            continue
        restored.append(dict(n=n, kind="answer", state=state, title="GX10 answer", stop=threading.Event(),
                             created=row.get("created"), finished=finished, path=str(path) if valid else "",
                             model=row.get("model") if row.get("model") in _PUBLIC_TAGS else None))
    with _JLOCK:
        if not _JOBS:
            _NEXT["n"] = max(last, _NEXT["n"])
            _JOBS.extend(restored)


def _save_jobs():
    # Workers and voice commands can publish updates at the same time.
    with _SAVE_LOCK:
        return _write_jobs()


def _write_jobs():
    keep = ("n", "kind", "title", "state", "eta", "started", "finished",
            "path", "first_chunk", "created", "model", "cancelling")
    # Keep active jobs visible even when newer requests finish first.
    active = {"queued", "running"}
    with _JLOCK:
        live = [j for j in _JOBS if j.get("state") in active]
        recent = [j for j in _JOBS if j.get("state") not in active]
        slots = max(0, 12 - len(live))
        rows = live + (recent[-slots:] if slots else [])
        waiting = [j.copy() for j in live if j["state"] == "queued"]
        positions = {j["n"]: i for i, j in enumerate(_ordered(waiting, time.time()), 1)}
        jobs = [{k: j.get(k) for k in keep} for j in rows]
        for row in jobs:
            row["position"] = positions.get(row["n"])
        last = _NEXT["n"]
    data = {"ts": time.time(), "last_id": last, "max_jobs": _max_jobs(), "parallel": _capacity(), "jobs": jobs}
    tmp = None
    try:
        with tempfile.NamedTemporaryFile("w", dir=Path(_JOBS_FILE).parent, delete=False) as f:
            tmp = f.name
            json.dump(data, f)
        os.replace(tmp, _JOBS_FILE)
        return True
    except OSError:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        return False


def _max_jobs():
    try:
        return max(1, min(6, int(_conf("MAX_JOBS", "3"))))
    except ValueError:
        return 3


def _parallel():
    """How many requests the GX10's Ollama really runs at once (its OLLAMA_NUM_PARALLEL; 1 until changed)."""
    try:
        return max(1, int(_conf("GX10_PARALLEL", "1")))
    except ValueError:
        return 1


def _summary(text, n=2):
    first = re.split(r"\n\s*\n|```", text.strip())[0]
    sents = re.split(r"(?<=[.!?])\s+", " ".join(first.split()))
    return " ".join(sents[:n])[:400]


def _announce_line(job):
    try:
        with open(_ANNOUNCE, "a") as f:
            f.write(json.dumps({"id": job["id"], "n": job["n"], "kind": job["kind"], "title": job["title"],
                                "path": job.get("path", ""),
                                "failed": job["state"] == "failed", "ts": time.time()}) + "\n")
    except OSError:
        pass


def _run_job(job):
    _save_jobs()
    sysmsg = _ANSWER_SYS
    try:
        def first(model):
            job["first_chunk"] = time.time()
            if isinstance(model, str) and model in _PUBLIC_TAGS:
                job["model"] = model
            _save_jobs()
        out = _ask_gx10(job["text"], job["hist"], sysmsg, started=job["started"], stop=job["stop"], show=False,
                        on_first=first)
        with _JLOCK:
            if job["stop"].is_set():
                raise Cancelled()
            path = _save_answer(out)
            job.update(finished=time.time(), path=path, summary=_summary(out), state="ready")
        _announce_line(job)
    except Cancelled:
        job.update(state="cancelled", finished=time.time())
    except Exception as e:
        with _JLOCK:
            job.update(state="cancelled" if job["stop"].is_set() else "failed", finished=time.time())
        if job["state"] == "failed":
            _announce_line(job)
    job.pop("cancelling", None)
    job.pop("text", None)
    job.pop("hist", None)
    _save_jobs()


def _worker():
    cleanup_at = 0

    while True:
        if time.monotonic() >= cleanup_at:
            _expire_results()
            cleanup_at = time.monotonic() + 3600
        _WAKE.wait(1.0); _WAKE.clear()
        try:                                        # jobs.sh cancel N
            n = int(open(_CANCEL_JOB).read().strip() or 0); os.unlink(_CANCEL_JOB)
            _cancel_n(n, "jobs.sh")
        except (OSError, ValueError):
            pass
        start = _claim()
        if start and not _save_jobs():
            with _JLOCK:
                for job in start:
                    job.update(state="failed", finished=time.time())
                    job.pop("text", None)
            _save_jobs()
            continue
        for job in start:
            threading.Thread(target=_run_job, args=(job,), daemon=True, name=f"gx10-job-{job['n']}").start()


def _start_bg(text, hist, secs, title, kind):
    with _JLOCK:
        if len(_JOBS) >= 30:
            finished = next((i for i, j in enumerate(_JOBS) if j["state"] not in ("queued", "running")), None)
            if finished is None:
                return "The job queue is full. Try again when a job finishes."
            del _JOBS[finished]
        _NEXT["n"] += 1
        job = {"id": f"{time.time():.3f}", "n": _NEXT["n"], "kind": kind, "title": title, "text": text,
               "hist": [], "eta": secs, "state": "queued", "started": 0.0, "created": time.time(),
               "stop": threading.Event()}
        job["brief"] = len(text) <= 500 and bool(re.search(
            r"\b(?:briefly|one sentence|in a sentence|short answer|just the (?:answer|number))\b", text, re.I))
        _JOBS.append(job)
    if not _save_jobs():
        with _JLOCK:
            if job["state"] == "queued":
                job.update(state="failed", finished=time.time())
                job.pop("text", None)
                return "Could not save the queue. The request was not started."
    _WAKE.set()
    return f"Job {job['n']} accepted. I'll tell you when it's ready."


def _job_line(j, now):
    if j["state"] == "running":
        if j.get("cancelling"):
            return f"job {j['n']} is cancelling."
        el = int(now - j["started"]); left = max(0, j["eta"] - el)
        tail = f"about {_spoken_secs(left)} to go" if left else "past the estimate"
        wait = ", generating" if j.get("first_chunk") else ", awaiting the first token"
        return f"job {j['n']}, {j['title']}, is running{wait}, {tail}."
    return {"queued": f"job {j['n']}, {j['title']}, is waiting in line.",
            "ready": f"job {j['n']}, {j['title']}, is ready.",
            "to_build": f"job {j['n']}, {j['title']}, is planned and waiting for your yes.",
            "building": f"job {j['n']}, {j['title']}, is being built on the Mac."}.get(j["state"], "")


def _status_answer():
    now = time.time()
    with _JLOCK:
        live = [j for j in _JOBS if j["state"] in ("queued", "running", "ready", "to_build", "building")]
    if not live:
        done = [j for j in _JOBS if j["state"] == "done" and now - (j.get("finished") or 0) < 1800]
        if done:
            j = done[-1]
            return f"Nothing is running. Job {j['n']}, {j['title']}, finished recently: {j.get('summary', '')}"
        return "I'm not working on anything right now."
    s = " ".join(_job_line(j, now) for j in live)
    return s[0].upper() + s[1:]


def _cancel_n(n, by):
    with _JLOCK:
        j = next((x for x in _JOBS if x["n"] == n), None)
        if not j or j["state"] not in ("queued", "running"):
            return None
        j["stop"].set()
        if j["state"] == "queued":
            j.update(state="cancelled", finished=time.time())
            j.pop("text", None)
        else:
            j["cancelling"] = True
    _save_jobs()
    if j["state"] == "running":
        return f"Cancellation requested for job {n}."
    return f"Cancelled job {n}, {j['title']}."


def _saved_report(job):
    """Open a single owner-only answer inside the results directory."""
    if _conf("SAVE_RESULTS", "off") != "on":
        return None
    path = Path(job.get("path") or "")
    if path.parent != Path(_RESULTS) or not re.fullmatch(r"athena-job-[a-z0-9_]+[.]txt", path.name):
        return None
    try:
        root = os.open(_RESULTS, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY)
        try:
            fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root)
        finally:
            os.close(root)
        with os.fdopen(fd, "rb") as source:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_mode & 0o077 or info.st_nlink != 1
                    or not 0 <= time.time() - info.st_mtime < 86400):
                return None
            data = source.read(24001)
        if len(data) > 24000:
            return "This report is too long for voice. Use jobs.sh show with its number."
        text = re.sub(r"```[\s\S]*?(?:```|$)", " Code omitted from speech. ", data.decode())
        return " ".join(_plain(text).split()) or None
    except (OSError, UnicodeError):
        return None


def _report_request(phrase):
    if not re.match(r"^(?:read|repeat|play) (?:the )?(?:full |latest |last |complete )*(?:report\b|result\b)", phrase):
        return None
    match = re.fullmatch(
        r"(?:read|repeat|play) (?:the )?(?:full |complete )?(?:(latest|last) (?:report|result)|"
        r"(?:report|result)(?: for)?(?: job)?(?: number)? #?([a-z]+|[0-9]{1,9}))", phrase)
    if not match:
        return "Which job number do you mean?"
    if _conf("SAVE_RESULTS", "off") != "on":
        return "Saved reports are disabled."
    with _JLOCK:
        if match[1]:
            job = max((j for j in _JOBS if j["state"] in ("ready", "done")),
                      key=lambda j: (j.get("finished") or 0, j["n"]), default=None)
        else:
            n = _n_of(match[2])
            job = next((j for j in _JOBS if j["n"] == n), None)
        if not job:
            return "I couldn't find that report. Please check the job number."
        if job["state"] not in ("ready", "done"):
            return f"Job {job['n']} is {job['state']}."
    body = _saved_report(job)
    if not body:
        return f"The saved answer for job {job['n']} is unavailable or expired."
    with _JLOCK:
        job["state"] = "done"
    _save_jobs()
    return f"Job {job['n']}. {body}"


def _job_control(text):
    """Require one complete job reference before selecting a result or cancelling."""
    phrase = " ".join(text.casefold().strip(" .?!,").split())
    phrase = re.sub(r"^(?:please |can you |could you )+", "", phrase)
    phrase = re.sub(r",? please$", "", phrase)
    if re.search(r"\b(?:never|do not|don't|don’t)\b", phrase) and re.search(r"\b(?:read|repeat|play)\b.*\b(?:job|report|result)\b", phrase):
        return "No report selected."
    report = _report_request(phrase)
    if report is not None:
        return report
    match = re.fullmatch(r"(read|repeat|cancel|abort|stop)(?: (.*))?", phrase)
    clarify = "Which job number do you mean?"
    if not match:
        if _CANCELQ.match(text) or _CANCELN.search(text):
            return clarify
        return None
    verb, arg = match[1], match[2] or ""
    if verb == "stop" and arg in ("", "talking"):
        return "Stopped speaking."
    ref = re.fullmatch(r"(?:the )?(?:jobs?\b(?: number\b)?|number\b|no\.|#)\s*#?\s*(.*)", arg)
    if not ref:
        if verb in ("cancel", "abort") or arg in ("", "it", "that", "all", "all jobs"):
            return clarify
        return None
    token = ref[1]
    n = _n_of(token) if re.fullmatch(r"[0-9]{1,9}|[a-z]+", token) else None
    if not n:
        return clarify
    if verb in ("cancel", "abort", "stop"):
        return _cancel_n(n, "voice") or "No matching job to cancel."
    with _JLOCK:
        job = next((item for item in _JOBS if item["n"] == n), None)
        if not job:
            return f"I don't have job {n}."
        if job["state"] not in ("ready", "done"):
            return f"Job {n} is {job['state']}."
        job["state"] = "done"
    _save_jobs()
    if job.get("summary"):
        return job["summary"]
    body = _saved_report(job)
    return _summary(body) if body else "The saved answer is unavailable or expired."


def _offered():
    """Jobs athena_hud has offered (asked 'read/show/open?' or 'do it now?') in the last 10 minutes."""
    try:
        d = json.load(open(_ANNOUNCED))
        return {int(k): v for k, v in d.items() if time.time() - v < 600}
    except Exception:
        return {}


def _pick(text, states):
    with _JLOCK:
        cand = [j for j in _JOBS if j["state"] in states]
    if not cand:
        return None, False
    m = _JOBNUM.search(text)
    if m:
        n = _n_of(m.group(1) or m.group(2))
        return next((j for j in cand if j["n"] == n), None), True
    low = text.lower()
    for j in reversed(cand):
        if any(w in low for w in j["title"].lower().split() if len(w) >= 4):
            return j, True
    return cand[-1], False


def _choice(text):
    if len(text) > 80:
        return None
    offered = _offered()
    named = bool(_JOBNUM.search(text))
    j, jnamed = _pick(text, ("ready",))
    if not j or not (j["n"] in offered or jnamed or named):
        return None
    if _C_LATER.search(text):
        return {"action": "block", "message": f"Okay, job {j['n']} is saved for later."}
    if _C_SHOW.search(text) or _C_OPEN.search(text):
        return {"action": "block", "message": "Use jobs.sh show with the job number in your own Terminal."}
    if _C_READ.search(text):
        return {"action": "block", "message": "Please say read job followed by one number."}
    return None


def _pre_llm_call(user_message=None, **kw):
    return _route(user_message, **kw)


def _route(user_message=None, **kw):
    text = str(user_message or "").strip()
    if not text or text.startswith("[Athena router]") or _BYE.match(text):
        return None
    if _routing_off():
        return None
    hist = kw.get("conversation_history")
    control = _job_control(text)
    if control is not None:
        return {"action": "block", "message": control}
    ch = _choice(text) if _JOBS else None
    if ch is not None:
        return ch
    if _STATUSQ.search(text) and len(text) < 120 and _JOBS:
        ans = _status_answer()
        return {"action": "block", "message": ans}
    route, _, _ = decide(text, hist)
    if route == "LOCAL":
        return None
    if not _reachable():
        return None
    t1 = time.time()
    secs = eta(route, _LAST["size"])
    title = "GX10 answer"
    if _conf("BACKGROUND", "off") == "on" and _conf("SAVE_RESULTS", "off") == "on":
        msg = _start_bg(text, [], secs, title, "answer")
        return {"action": "block", "message": msg}
    w = _words(secs) if secs >= 120 else _words(secs) + " seconds"
    say = f"Sending this to the GX10 for advice, about {w}."
    _status(job=f"{t1:.3f}", route=route, stage="thinking", title=title,
            eta=secs, started=t1, chars=0, say=say, bg=False, queued=0)
    try:
        out = _ask_gx10(text, [], _ANSWER_SYS, started=t1)
    except Cancelled:
        _status(stage="cancelled")
        return {"action": "block", "message": "Cancelled."}
    except Exception as e:
        _status(stage="failed")
        return None
    _status(stage="done")
    return {"action": "block", "message": _plain(out)}


def _warm_judge():
    try:
        judge("hello", None, timeout=90)
    except Exception as e:
        pass


def register(ctx) -> None:
    ctx.register_hook("pre_llm_call", _pre_llm_call)
    ctx.register_hook("pre_tool_call", _block_tools)
    if "gateway" in sys.argv:
        threading.Thread(target=_warm_judge, daemon=True, name="gx10-judge-warm").start()
        _expire_results()
        _restore_jobs()
        _save_jobs()
        threading.Thread(target=_worker, daemon=True, name="gx10-bg-worker").start()
