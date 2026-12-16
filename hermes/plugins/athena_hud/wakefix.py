"""Athena wake/conversation fixes v2 (loaded by the athena_hud plugin).
1. Whisper-assisted wake word: the built-in "hey athena" keyword engine misses most real voices,
   so short utterances heard while idle are also checked with local Whisper. The name must be
   near the START of what was said (so "...hey Athena..." in the middle of meeting talk is ignored),
   and Athena never wakes on her own voice.
2. Conversation mode after the wake word: up to 8 s to start talking, end of speech after ~1.8 s of
   quiet, mic sensitivity tuned to the room. If nothing is heard right after the wake word she says
   "Sorry, I didn't catch that" and listens again; when the conversation ends she says "Standing by."
3. A supervisor restarts the wake listener if it ever stops while Athena is idle.
4. Speed: speech-to-text is pre-loaded, and a short "On it" plays only for slower replies.
Speech is not debug-logged."""
import difflib, os, random, re, subprocess, tempfile, threading, time, wave, queue

_TTS = os.path.expanduser("~/athena-clean/bin/athena-tts")
_CACHE = os.path.expanduser("~/athena-clean/run/sounds")
_PRE = {"hey", "hi", "hello", "okay", "ok", "yo", "hay", "hei", "a", "yeah", "here", "he"}
# Common phonetic spellings of the wake word.
_ALIASES = {"athena", "athina", "atina", "atena", "athene", "astina", "asthena", "tina", "teena", "dina",
            "deena", "tena", "thena", "athenah", "ethina", "athenna"}
_MAX_NAME_POS = 2          # name must be among the first 3 words of an utterance
_pending_cmd = {"text": None}
_ns = {}
SHARED = {"floor": 150.0, "speaking_until": 0.0, "awaiting_first": False, "in_conv": False,
          "last_req": ("", 0.0), "idle_since": None, "cont_stale_since": None, "sup_t": 0.0,
          "side_open": False, "want_mic": False, "rec_started": 0.0, "last_block": 0.0,
          "restarted_at": 0.0, "orig_resume": None, "session": 0}
ACKS = ["On it.", "One moment.", "Sure, give me a second."]
NOT_CAUGHT = "Sorry, I didn't catch that. I'm listening."
END_LINES = ("Standing by.", "I didn't hear anything, so I'll stand by.")


def _norm(t):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z' ]", " ", (t or "").lower())).strip()


def _sim(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio()


def match_wake(text, max_pos=_MAX_NAME_POS):
    """Match an initial greeting and slice the original command at the name."""
    text = text or ""
    names = {"athena", "athina", "athene", "atena"}
    for i, token in enumerate(re.finditer(r"[\w']+", text)):
        if i > max_pos:
            break
        word = token.group().casefold()
        if word in names or any(word == prefix + name for prefix in ("hey", "hi") for name in names):
            return text[token.end():].lstrip(" \t\n,.:;!?")
        if word not in _PRE:
            break
    return None


def pending_command(text, natural):
    """Never submit a partial utterance cut off by the recording limit."""
    return text if natural and text else None


_BYE_WORDS = {"bye", "by", "buy", "bi", "bai", "goodbye", "good-bye", "byebye"}


def is_bye(text):
    """Fuzzy "Bye Athena" (Whisper hears "Biasina", "by Astina", "Bye, Athena")."""
    w = _norm(text).replace("good bye", "goodbye").split()
    if not w or len(w) > 10:
        return False
    for i, tok in enumerate(w):
        nxt = w[i + 1] if i + 1 < len(w) else ""
        if tok in _BYE_WORDS and len(nxt) >= 4 and (nxt in _ALIASES or nxt in ("tiva", "diva", "teva", "tita", "epina", "asina", "astina", "assina", "athina", "atina", "tina", "sina")
                                                   or _sim(nxt, "athena") >= 0.65):
            return True
        if tok in ("biasina", "byasina", "biathena", "byathena", "byeathena", "byeasina",
                   "yassina", "yasina", "yasena", "yathena", "vyasina", "piasina", "pyasina", "biyasina",
                   "bayasina", "baiasina", "myasena", "myasina", "buyasina", "biastina", "byastina", "byeastina", "bayathena") \
                or (tok.startswith("b") and _sim(tok, "byeathena") >= 0.75):
            return True
        # short utterance that is one mangled "byeathena" word (added 2026-11-17: "Yassina")
        if len(w) <= 3 and len(tok) >= 6 and tok[0] in "bpvym" and tok.endswith(("asina", "assina", "athena", "astina", "asena")):
            return True
    return False


def speaking():
    if time.time() < SHARED["speaking_until"]:
        return True
    try:
        from tools.voice_mode import is_audio_output_active
        return bool(is_audio_output_active())
    except Exception:
        return False


class HybridWake:
    """Wraps the built-in engine; also runs local Whisper on short utterances (one worker, queued)."""

    def __init__(self, base):
        self.base, self.last_match = base, None
        self.frame_length = getattr(base, "frame_length", 1280)
        self._fired = threading.Event()
        self._q = queue.Queue(maxsize=3)
        self.floor, self.buf, self.speech, self.silent = 150.0, [], 0, 0
        self.pre = []                        # last 0.4 s before speech starts, so a soft "Hey" isn't clipped
        self.hist = []                       # recent frame levels: the room's background = their 20th percentile
        threading.Thread(target=self._worker, daemon=True, name="athena-wake-whisper").start()

    def process(self, frame):
        import numpy as np
        SHARED["wk_frames"] = SHARED.get("wk_frames", 0) + 1
        SHARED["wk_last"] = time.time()
        SHARED["wk_q"] = self._q.qsize()
        SHARED["wk_floor"] = round(self.floor)
        SHARED["wk_buf"] = len(self.buf)
        if self._fired.is_set():
            self._fired.clear()
            return True
        if speaking():                      # never wake on Athena's own voice
            self.buf, self.speech, self.silent = [], 0, 0
            return False
        # The built-in engine is no longer used to wake: it fired mid-sentence on "Hey Athena, what time
        # is it?", so the mic opened after the question was already said. Whisper hears the whole
        # sentence and sends it in one go (and caught 18/20 test clips vs 8/20 for the built-in engine).
        rms = float(np.sqrt(np.mean(frame.astype(np.float32) ** 2))) if len(frame) else 0.0
        self.hist = (self.hist + [rms])[-75:]          # last 6 s
        if len(self.hist) >= 10:
            self.floor = float(np.percentile(self.hist, 20))
            SHARED["floor"] = self.floor
        loud = rms > max(300.0, self.floor * 2.0)       # speech = clearly above the room's background
        if not self.buf and not loud:
            self.pre = (self.pre + [frame.copy()])[-5:]
            return False
        if not self.buf:
            self.buf, self.pre = list(self.pre), []
        self.buf.append(frame.copy()); self.speech += loud
        self.silent = 0 if loud else self.silent + 1
        natural = self.silent >= 7           # 0.56 s pause ends an utterance
        if natural or len(self.buf) >= 100:  # or 8 s max
            buf, speech = self.buf, self.speech
            self.buf, self.speech, self.silent = [], 0, 0
            if speech >= 3:
                try:
                    self._q.put_nowait((np.concatenate(buf), natural))
                except queue.Full:
                    pass
        return False

    def _worker(self):
        while True:
            audio, natural = self._q.get()
            self._whisper(audio, natural)

    def _whisper(self, audio, natural):
        SHARED["wk_t0"] = time.time()
        try:
            self._whisper2(audio, natural)
        finally:
            SHARED["wk_t0"] = 0

    def _whisper2(self, audio, natural):
        fd, path = tempfile.mkstemp(suffix=".wav", prefix="athena-wake-"); os.close(fd)
        try:
            with wave.open(path, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(audio.tobytes())
            from tools.voice_mode import transcribe_recording
            text = (transcribe_recording(path) or {}).get("transcript", "")
            rest = match_wake(text)
            if rest is not None and not speaking():
                # One-breath request only when the utterance ended naturally (not cut at 8 s).
                _pending_cmd["text"] = pending_command(rest, natural)
                self._fired.set()
        except Exception as e:
            pass
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass

    def reset(self):
        self.buf, self.speech, self.silent = [], 0, 0
        self._fired.clear()
        try:
            while True:
                self._q.get_nowait()
        except queue.Empty:
            pass
        try:
            self.base.reset()
        except Exception:
            pass

    def close(self):
        try:
            self.base.close()
        except Exception:
            pass


def _sound(text):
    """Pre-rendered short phrase in the current voice (cached wav path, or None)."""
    os.makedirs(_CACHE, exist_ok=True)
    voice = ""
    try:
        for line in open(os.path.expanduser("~/athena-clean/athena.conf")):
            stripped = line.strip()
            if stripped.startswith(("VOICE=", "SPEED=")):
                value = stripped.split("=", 1)[1].split("#")[0].strip().strip('"').strip("'")
                voice += value
    except OSError:
        pass
    key = re.sub(r"[^a-z]+", "_", text.lower()).strip("_") + "-" + re.sub(r"[^a-z0-9]", "", voice.lower())
    wav = os.path.join(_CACHE, key + ".wav")
    if os.path.isfile(wav) and os.path.getsize(wav) > 1000:
        return wav
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write(text)
        ok = subprocess.run([_TTS, f.name, wav], capture_output=True, timeout=60).returncode == 0
        os.unlink(f.name)
        return wav if ok else None
    except Exception:
        return None


def play(text, wait=True):
    if SHARED.get("muted"):
        return
    wav = _sound(text)
    if not wav or SHARED.get("muted"):
        return
    SHARED["speaking_until"] = time.time() + 1.0
    p = subprocess.Popen(["afplay", wav])
    if wait:
        try:
            p.wait(timeout=20)
        except Exception:
            pass
    SHARED["speaking_until"] = time.time() + (0.8 if wait else 2.5)


def _acknowledge(cli, sent):
    time.sleep(0.65)
    done = getattr(cli, "_voice_tts_done", None)
    if (SHARED["last_req"][1] != sent or not SHARED["in_conv"]
            or _ns["dismissed"].is_set() or _ns["background"].is_set()
            or not getattr(cli, "_agent_running", False)
            or SHARED["speaking_until"] > sent or speaking()
            or (done is not None and not done.is_set())):
        return
    play(random.choice(ACKS), False)


def note_request(cli, text):
    """Called just before a request goes to the model: clear 'awaiting', speak a quick acknowledgement."""
    SHARED["awaiting_first"] = False
    t = (text or "").strip()
    last, ts = SHARED["last_req"]
    if not t or (t == last and time.time() - ts < 30):
        return
    SHARED["last_req"] = (t, time.time())
    if SHARED["in_conv"] and getattr(cli, "_voice_mode", False) and not _ns["dismissed"].is_set() \
            and not _ns["background"].is_set():
        threading.Thread(target=_acknowledge, args=(cli, SHARED["last_req"][1]), daemon=True).start()


def end_conversation(cli, reason):
    SHARED["in_conv"], SHARED["awaiting_first"] = False, False
    try:
        cli._voice_continuous = False
    except Exception:
        pass
    pass


def conversation_busy(cli):
    """True while a conversation owns the mic/speaker (the wake listener must stay closed then)."""
    if cli is None:
        return False
    done = getattr(cli, "_voice_tts_done", None)
    return bool(getattr(cli, "_voice_continuous", False) or getattr(cli, "_voice_recording", False)
                or getattr(cli, "_voice_processing", False) or (done is not None and not done.is_set())
                or speaking() or SHARED["side_open"])


def _wait_side_closed(limit=1.5):
    end = time.time() + limit
    while SHARED["side_open"] and time.time() < end:
        time.sleep(0.05)


def install(dismissed, say, background):
    _ns.update(dismissed=dismissed, say=say, background=background)
    from tools import wake_word as ww
    if not getattr(ww, "_athena_patched", False):
        orig_build = ww._build_engine
        ww._build_engine = lambda cfg: HybridWake(orig_build(cfg))
        # ROOT-CAUSE FIX: Hermes re-opened the wake mic while Athena was still mid-conversation
        # (talking / about to listen again). Two mic streams opening and closing at once wedged
        # macOS audio, after which neither the wake word nor listening worked until a restart.
        orig_resume = ww.resume_listening
        SHARED["orig_resume"] = orig_resume

        def resume_listening(*, owner):
            if conversation_busy(owner):
                return True          # stay paused; the Athena supervisor re-opens it once idle
            _wait_side_closed()
            SHARED["wk_opened"] = time.time()
            return orig_resume(owner=owner)
        ww.resume_listening = resume_listening
        ww._athena_patched = True
    from tools import voice_mode as vm
    if not getattr(vm.AudioRecorder, "_athena_patched", False):
        orig_start = vm.AudioRecorder.start

        def start(self, *a, **k):
            # Tune to the room: the webcam mic's quiet-room level is ~50-150, a voice 2-3 m away ~200-600.
            self._max_wait = 8.0
            self._silence_duration = 1.8
            self._max_recording_seconds = 30.0
            self._silence_threshold = int(min(1500, max(200, SHARED["floor"] * 1.6)))
            SHARED["want_mic"] = True
            _wait_side_closed()      # never open two mic streams at the same moment
            SHARED["rec_started"] = SHARED["last_block"] = time.time()
            try:
                return orig_start(self, *a, **k)
            finally:
                SHARED["want_mic"] = False
        vm.AudioRecorder.start = start
        orig_block = vm.AudioRecorder._on_audio_block

        def on_block(self, *a, **k):
            SHARED["last_block"] = time.time()
            return orig_block(self, *a, **k)
        vm.AudioRecorder._on_audio_block = on_block
        vm.AudioRecorder._athena_patched = True
    from hermes_cli.cli_voice_mixin import CLIVoiceMixin as M
    if not getattr(M, "_athena_patched", False):
        orig_wake = M._on_wake_word
        orig_restart = M._voice_restart_recording_async

        def on_wake(self):
            dismissed.clear()
            background.clear()
            cmd, _pending_cmd["text"] = _pending_cmd["text"], None
            busy = self._agent_running or self._voice_recording or getattr(self, "_voice_processing", False)
            if busy:
                return
            SHARED["in_conv"] = True
            SHARED["session"] += 1
            if cmd:
                try:
                    from tools.wake_word import pause_listening
                    from cli import _VoiceInputMessage, _cprint
                    if pause_listening(owner=self):
                        self._wake_suspended = True
                        with self._voice_lock:
                            self._voice_mode = True
                        self._voice_continuous, self._no_speech_count = True, 0
                        SHARED["awaiting_first"] = False
                        _cprint("\n[Athena] Request received")
                        self._pending_input.put(_VoiceInputMessage(cmd))
                        return
                except Exception as e:
                    pass
            SHARED["awaiting_first"] = True
            orig_wake(self)
            if getattr(self, "_voice_recording", False):
                self._voice_continuous, self._no_speech_count = True, 0
            else:
                SHARED["in_conv"] = False

        def restart(self):
            if SHARED["awaiting_first"] and getattr(self, "_no_speech_count", 0) == 1 and not dismissed.is_set():
                def run():
                    play(NOT_CAUGHT)
                    time.sleep(0.2)
                    orig_restart(self)
                threading.Thread(target=run, daemon=True).start()
                return
            orig_restart(self)
        M._on_wake_word = on_wake
        M._voice_restart_recording_async = restart
        M._athena_patched = True

    def warm():
        time.sleep(3)
        t0 = time.time()
        try:
            import numpy as np
            from tools.voice_mode import transcribe_recording
            fd, path = tempfile.mkstemp(suffix=".wav", prefix="athena-warm-"); os.close(fd)
            with wave.open(path, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
                w.writeframes((np.random.randn(16000) * 30).astype(np.int16).tobytes())
            transcribe_recording(path); os.unlink(path)
        except Exception as e:
            pass
        for s in ACKS + [NOT_CAUGHT, *END_LINES]:
            _sound(s)
    threading.Thread(target=warm, daemon=True, name="athena-warm").start()


def watch_conversation_end(cli, state):
    cont = bool(getattr(cli, "_voice_continuous", False))
    if state.get("cont") and not cont and not getattr(cli, "_agent_running", False) \
            and not getattr(cli, "_voice_recording", False):
        first, was = SHARED["awaiting_first"], SHARED["in_conv"]
        quiet = _ns["dismissed"].is_set() or _ns["background"].is_set()
        end_conversation(cli, "bye" if quiet else "silence")
        if was and not quiet:
            threading.Thread(target=play, args=(END_LINES[1] if first else END_LINES[0],), daemon=True).start()
    state["cont"] = cont


def supervise(cli):
    """Keep the wake listener alive: if Athena is idle and the listener is not running, bring it back."""
    now = time.time()
    if now - SHARED["sup_t"] < 2.0:
        return
    SHARED["sup_t"] = now
    try:
        from tools import wake_word as ww
        rec = getattr(cli, "_voice_recording", False) or getattr(cli, "_voice_processing", False)
        agent = getattr(cli, "_agent_running", False)
        done = getattr(cli, "_voice_tts_done", None)
        tts = done is not None and not done.is_set()
        cont = getattr(cli, "_voice_continuous", False)
        # A conversation flag left on with nothing happening for 25 s is stale: end it.
        if cont and not (rec or agent or tts or speaking()):
            SHARED["cont_stale_since"] = SHARED["cont_stale_since"] or now
            if now - SHARED["cont_stale_since"] > 25:
                end_conversation(cli, "stale conversation flag cleared")
                SHARED["cont_stale_since"] = None
        else:
            SHARED["cont_stale_since"] = None
        # Safety net: if macOS audio ever wedges (mic delivers nothing for 10 s while listening),
        # restart Athena's assistant window automatically (at most once every 10 minutes).
        rc = getattr(cli, "_voice_recorder", None)
        live = getattr(rc, "is_recording", False) if rc is not None else False
        live = bool(live() if callable(live) else live)
        if live and SHARED["rec_started"] and now - SHARED["rec_started"] > 10 \
                and now - SHARED["last_block"] > 10 and now - SHARED["restarted_at"] > 600:
            SHARED["restarted_at"] = now
            subprocess.Popen(["/bin/bash", "-c", "sleep 1; ~/athena-clean/stop.sh --keep-model; sleep 2; ~/athena-clean/start.sh"],
                             start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        busy = rec or agent or tts or cont or speaking() or SHARED["side_open"] or not cli._pending_input.empty()
        try:
            with open(os.path.expanduser("~/athena-clean/run/supervisor.json"), "w") as f:
                import json
                json.dump({"t": time.strftime("%H:%M:%S"), "rec": bool(rec), "agent": bool(agent), "tts": tts,
                           "cont": bool(cont), "speaking": speaking(), "side_open": SHARED["side_open"],
                           "pending": not cli._pending_input.empty(), "listening": ww.is_listening(),
                           "owns": ww.owns_listener(cli), "suspended": getattr(cli, "_wake_suspended", None),
                           "wake_active": getattr(cli, "_wake_word_active", None),
                           "wk_frames": SHARED.get("wk_frames"), "wk_age": round(now - SHARED.get("wk_last", 0), 1),
                           "wk_q": SHARED.get("wk_q"), "wk_floor": SHARED.get("wk_floor"), "wk_buf": SHARED.get("wk_buf"),
                           "worker_busy_s": round(now - SHARED["wk_t0"], 1) if SHARED.get("wk_t0") else 0,
                           "audio_out": speaking()}, f)
        except Exception:
            pass
        if busy:
            SHARED["idle_since"] = None
            return
        SHARED["idle_since"] = SHARED["idle_since"] or now
        if now - SHARED["idle_since"] < 1.5:
            return
        if ww.is_listening() and ww.owns_listener(cli):
            # Self-heal: macOS sometimes hands the wake listener a mic stream that delivers no audio
            # (after another stream was just closed). If no audio arrives for 5 s, reopen it.
            last = SHARED.get("wk_last", 0)
            opened = SHARED.get("wk_opened", 0)
            if now - max(last, opened) > 5 and now - SHARED.get("wk_heal", 0) > 8:
                SHARED["wk_heal"] = now
                try:
                    ww.pause_listening(owner=cli)
                    time.sleep(0.3)
                    if (SHARED["orig_resume"] or ww.resume_listening)(owner=cli):
                        cli._wake_suspended = False
                        SHARED["wk_opened"] = time.time()
                except Exception as e:
                    pass
            return
        if ww.owns_listener(cli) and (SHARED["orig_resume"] or ww.resume_listening)(owner=cli):
            cli._wake_suspended = False
            SHARED["wk_opened"] = time.time()
            return
        ok = cli._start_wake_word_listener(announce=False)
    except Exception as e:
        pass
