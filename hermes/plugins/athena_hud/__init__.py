"""Athena helper plugin v1.4 (only active when started by ~/athena-clean/start.sh, i.e. ATHENA_HUD=1).
1. Publishes the voice state (idle/listening/thinking/speaking) to ~/athena-clean/run/state.json
   for the full-screen visual, and keeps spoken replies on (athena.conf SPEAK_REPLIES).
   During a conversation the visual stays up (listening) between turns instead of flickering off.
2. "Bye Athena": ends the conversation without cancelling work. As a request: answered locally
   and the visual hides. While Athena is working or talking: visual hides, speech muted, task keeps
   running; when done the result is printed in the Athena terminal plus one short spoken "done" line.
   "Hey Athena" reopens the visual in the same conversation.
3. Interrupting: say "Athena, stop" while she is talking and she stops
   talking and listens. Other talking over her is ignored (it never cancels her work).
4. Wake/listen fixes, supervisor and speed-ups live in wakefix.py."""
import signal
from pathlib import Path
import gc, json, os, re, subprocess, sys, tempfile, threading, time, weakref

_STATE = os.path.expanduser("~/athena-clean/run/state.json")
_REQ = os.path.expanduser("~/athena-clean/run/last_request.json")
_DISMISS = os.path.expanduser("~/athena-clean/run/dismiss")        # written by the visual when Esc is pressed
_LISTEN_TIMEOUT_S = 45     # listening longer than this = stuck: end the conversation, hide the visual
_BUSY_HIDE_S = 180         # thinking/speaking longer than this: hide the visual (work continues)   # gateway process -> Terminal process
_IS_GATEWAY = "gateway" in sys.argv
_CONF = os.path.expanduser("~/athena-clean/athena.conf")
_TTS = os.path.expanduser("~/athena-clean/bin/athena-tts")
_BYE = re.compile(r"^(ok |okay )?(good ?bye|bye( bye)?|by|bye-bye)( now)?,? athena$")
_BYE_ANY = re.compile(r"\b(good ?bye|bye( bye)?|by|bye-bye)( now)? athena\b")
_STOP = re.compile(r"^(athena )?(stop|stop talking|cancel|cancel that|cancel it|wait|hold on|quiet|shush)( athena)?$")
_STATUS = os.path.expanduser("~/athena-clean/run/status.json")   # gx10_router job status (spoken ETA)
_ANNOUNCE = os.path.expanduser("~/athena-clean/run/announce.jsonl")  # finished background GX10 jobs (gx10_router)
_ann = {"pos": None, "pending": []}
_ANNOUNCED = os.path.expanduser("~/athena-clean/run/announced.json")   # job numbers offered + when (gx10_router reads)


def _mark_offered(ns):
    try:
        d = json.load(open(_ANNOUNCED))
    except Exception:
        d = {}
    d = {k: v for k, v in d.items() if time.time() - v < 3600}
    for n in ns:
        d[str(n)] = time.time()
    try:
        with open(_ANNOUNCED + ".tmp", "w") as f:
            json.dump(d, f)
        os.replace(_ANNOUNCED + ".tmp", _ANNOUNCED)
    except OSError:
        pass


def _read_announcements():
    try:
        size = os.path.getsize(_ANNOUNCE)
    except OSError:
        _ann["pos"] = 0 if _ann["pos"] is None else _ann["pos"]
        return
    if _ann["pos"] is None or size < _ann["pos"]:
        _ann["pos"] = size if _ann["pos"] is None else 0      # at startup skip old ones
        return
    if size == _ann["pos"]:
        return
    with open(_ANNOUNCE) as f:
        f.seek(_ann["pos"])
        for line in f:
            try:
                _ann["pending"].append(json.loads(line))
            except ValueError:
                pass
        _ann["pos"] = f.tell()


def _announce(batch, cli, speak):
    """Print finished background jobs in the Athena window, then ask what the user wants (never over the user).
    After asking, open the mic exactly like a wake word would (no new mic stream), so the user can just answer."""
    from cli import _cprint
    for a in batch:
        try:
            if a.get("failed"):
                _cprint(f"\n[Athena] Job {a.get('n')} failed on the GX10: {a.get('title')}")
            else:
                _cprint(f"Job {int(a['n'])} ready. Use jobs.sh show to review the answer.")
        except Exception as e:
            pass
    ok = [a for a in batch if not a.get("failed")]
    bad = [a for a in batch if a.get("failed")]
    parts = [f"Job {a['n']} failed." for a in bad]
    for a in ok:
        parts.append(f"Job {a['n']} is ready. Would you like a summary?")
    text = " ".join(parts)
    _mark_offered([a["n"] for a in ok])
    if not speak or not text or _muted.is_set():
        return
    wf = _WF.get("mod")
    try:
        if wf:
            wf.SHARED["speaking_until"] = time.time() + 120
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write(text)
        wav = f.name[:-4] + ".wav"
        if subprocess.run([_TTS, f.name, wav], capture_output=True, timeout=90).returncode == 0 and not _muted.is_set():
            subprocess.run(["afplay", wav], timeout=120)
        for p in (f.name, wav):
            try:
                os.unlink(p)
            except OSError:
                pass
    except Exception as e:
        pass
    finally:
        if wf:
            wf.SHARED["speaking_until"] = time.time() + 0.8
    if ok and _conf("ASK_AFTER_READY", "on") in ("on", "1", "yes", "true"):
        try:
            time.sleep(0.3)
            if not (cli._agent_running or cli._voice_recording or getattr(cli, "_voice_processing", False)):
                cli._on_wake_word()              # same path as "Hey Athena": listen for the answer
                if wf:
                    wf.SHARED["awaiting_first"] = False    # no "didn't catch that" if the user stays quiet
                pass
        except Exception as e:
            pass


_started = False
_cli_ref = None
_dismissed = threading.Event()
_background = threading.Event()
_lock = threading.Lock()
_WF = {}
_conv = {}


def _norm(text):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z\- ]", " ", (text or "").lower())).strip()


def _conf(key, default="on"):
    try:
        with open(_CONF, encoding="utf-8") as settings:
            for line in settings:
                if line.strip().upper().startswith(key + "="):
                    return line.split("=", 1)[1].strip().lower()
    except OSError:
        pass
    return default


def _cli():
    global _cli_ref
    c = _cli_ref() if _cli_ref else None
    if c is None:
        for o in gc.get_objects():
            try:
                if type(o).__name__ == "HermesCLI":
                    c = o
                    break
            except Exception:
                continue
        _cli_ref = weakref.ref(c) if c is not None else None
    return c


def _afplay_running():
    try:
        return subprocess.run(["pgrep", "-P", str(os.getpid()), "afplay"],
                              capture_output=True, timeout=2).returncode == 0
    except Exception:
        return False


_muted = threading.Event()
_player_lock = threading.RLock()
_paused = None
_control_dir = Path(_STATE).parent / "playback"


def _player():
    try:
        from tools import voice_mode
        proc = getattr(voice_mode, "_active_playback", None)
        if proc and proc.poll() is None and isinstance(proc.args, (list, tuple)) and proc.args:
            if os.path.basename(proc.args[0]) == "afplay":
                return proc
    except (ImportError, OSError, TypeError):
        pass
    return None


def _pause(enabled):
    """Only signal the active Hermes child. Never accept a PID from the display."""
    global _paused
    with _player_lock:
        proc = _player()
        if _paused is not None and _paused is not proc:
            old, _paused = _paused, None
            if old.poll() is None:
                old.send_signal(signal.SIGCONT)
        if not proc:
            return False
        if enabled and _paused is None:
            proc.send_signal(signal.SIGSTOP)
            _paused = proc
        elif not enabled and _paused is proc:
            proc.send_signal(signal.SIGCONT)
            _paused = None
        return True


def _spoken_command(text):
    # Match the complete utterance. Never act on a suffix of a longer phrase.
    phrase = re.sub(r"[^a-z0-9']+", " ", text.casefold()).strip()
    phrase = re.sub(r"^(?:hey )?athena ", "", phrase)
    return {"pause": "pause", "pause reading": "pause", "continue": "resume",
            "resume": "resume", "stop": "interrupt", "stop talking": "interrupt",
            "interrupt": "interrupt", "mute": "mute", "stand by": "stop"}.get(phrase)


def _control(cli, action):
    if action in ("pause", "resume"):
        return _pause(action == "pause")
    if action == "stop":
        return _go_background(cli) if getattr(cli, "_agent_running", False) else _hard_end(cli, "Stop")
    if action in ("mute", "unmute"):
        if action == "mute":
            _muted.set()
        else:
            _muted.clear()
        if _WF.get("mod"):
            _WF["mod"].SHARED["muted"] = _muted.is_set()
        cli._voice_tts = not _muted.is_set() and _conf("SPEAK_REPLIES") in ("1","on","true","yes")
    if action in ("interrupt", "mute"):
        _mute()


def _controls(cli):
    if _control_dir.is_symlink():
        return
    for path in sorted(_control_dir.glob("*.cmd")):
        try:
            # Filename contains a timestamp, a session number and a fixed verb.
            path.unlink()
            stamp, session, verb = path.stem.split("-")
            current = _WF["mod"].SHARED["session"] if _WF.get("mod") else 0
            if session == str(current) and 0 <= time.time_ns() - int(stamp) < 3_000_000_000:
                _control(cli, verb)
        except (OSError, ValueError):
            continue


def _mute():
    try:
        _pause(False)
    except OSError:
        pass
    try:
        from tools.voice_mode import stop_playback
        stop_playback()
    except Exception:
        pass
    subprocess.run(["pkill", "-P", str(os.getpid()), "afplay"], capture_output=True)


def _say(text):
    if _muted.is_set():
        return
    try:
        if _WF.get("mod"):
            _WF["mod"].play(text)
            return
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write(text)
        wav = f.name[:-4] + ".wav"
        if subprocess.run([_TTS, f.name, wav], capture_output=True, timeout=60).returncode == 0:
            subprocess.run(["afplay", wav], timeout=60)
        for p in (f.name, wav):
            try:
                os.unlink(p)
            except OSError:
                pass
    except Exception:
        pass


def _write(state):
    os.makedirs(os.path.dirname(_STATE), exist_ok=True)
    tmp = _STATE + ".tmp"
    sess = _WF["mod"].SHARED["session"] if _WF.get("mod") else 0
    with open(tmp, "w") as f:
        json.dump({"state": state, "ts": time.time(), "pid": os.getpid(), "session": sess, "muted": _muted.is_set(), "paused": _paused is not None, "can_pause": _player() is not None}, f)
    os.replace(tmp, _STATE)


def _end_conv(cli, reason):
    if _WF.get("mod"):
        _WF["mod"].end_conversation(cli, reason)
    else:
        cli._voice_continuous = False


def _hard_end(cli, reason):
    """End the conversation completely: stop listening and talking, hide the visual."""
    _dismissed.set()
    _mute()
    _end_conv(cli, reason)
    def stop_voice():
        try:
            cli._disable_voice_mode()
        except Exception as e:
            pass
    threading.Thread(target=stop_voice, daemon=True).start()


def _go_background(cli):
    with _lock:
        if _background.is_set():
            return
        _background.set()
        _dismissed.set()
    _mute()
    _end_conv(cli, "bye heard while working")
    try:
        from cli import _cprint
        _cprint("\n[Athena] Bye heard. I'll keep working on this in the background and post the result here.")
    except Exception:
        pass


def _state_loop():
    last, last_write, last_conf, speak, was_running = None, 0.0, 0.0, True, False
    since = time.time()
    while True:
        try:
            cli = _cli()
            if cli is None:
                time.sleep(1.0)
                continue
            now = time.time()
            _controls(cli)
            if _paused is not None and _paused is not _player():
                _pause(False)
            if now - last_conf > 5:
                speak, last_conf = _conf("SPEAK_REPLIES") in ("on", "1", "yes", "true"), now
            rec = getattr(cli, "_voice_recording", False)
            running = getattr(cli, "_agent_running", False)
            busy = getattr(cli, "_voice_processing", False) or running
            done = getattr(cli, "_voice_tts_done", None)
            tts_pending = done is not None and not done.is_set()
            playing = _afplay_running()
            wf = _WF.get("mod")
            if wf and playing:
                wf.SHARED["speaking_until"] = max(wf.SHARED["speaking_until"], now + 0.8)
            if _muted.is_set():
                cli._voice_tts = False
                if playing:
                    _mute()
            if _background.is_set():
                cli._voice_tts = False
                if playing:
                    _mute()
                if was_running and not running and not tts_pending:
                    _background.clear()
                    cli._voice_tts = speak and not _muted.is_set()
                    threading.Thread(target=_say, daemon=True, args=(
                        "I've finished that task. The result is in the Athena window.",)).start()
            elif speak and not _muted.is_set() and not getattr(cli, "_voice_tts", False):
                cli._voice_tts = True
            was_running = running
            try:     # gx10_router started a GX10 job: say the estimated wait once
                st = json.load(open(_STATUS))
                if st.get("job") != _conv.get("eta_job") and st.get("say") and now - st.get("started", 0) < 10:
                    _conv["eta_job"] = st.get("job")
                    if speak and not _background.is_set() and not _dismissed.is_set():
                        def say_eta(t=st["say"]):
                            for _ in range(20):          # let "On it." finish first
                                if not _afplay_running():
                                    break
                                time.sleep(0.1)
                            _say(t)
                        threading.Thread(target=say_eta, daemon=True).start()
            except (OSError, ValueError):
                pass
            try:
                m = os.path.getmtime(_REQ)
                if m != _conv.get("req_m"):
                    first = "req_m" not in _conv
                    _conv["req_m"] = m
                    r = json.load(open(_REQ))
                    if not first and now - r.get("ts", 0) < 30:
                        if r.get("bye"):
                            _dismissed.set(); _end_conv(cli, "bye request")
                        elif wf:
                            wf.note_request(cli, str(r.get("ts", "")))
            except (OSError, ValueError):
                pass
            if os.path.exists(_DISMISS):
                try:
                    os.unlink(_DISMISS)
                except OSError:
                    pass
                if getattr(cli, "_agent_running", False):
                    _go_background(cli)
                else:
                    _hard_end(cli, "Esc pressed on the visual")
            if wf:
                wf.watch_conversation_end(cli, _conv)
                wf.supervise(cli)
            in_conv = bool(wf and wf.SHARED["in_conv"])
            if rec:
                _dismissed.clear()
                state = "listening"
            elif _dismissed.is_set():
                state = "idle"
            elif playing:
                state = "speaking"
            elif busy or tts_pending:
                state = "thinking"
            elif in_conv and getattr(cli, "_voice_continuous", False):
                state = "listening"          # between turns: keep the visual up
            else:
                state = "idle"
            if state != last:
                since = now
            if state == "listening" and now - since > _LISTEN_TIMEOUT_S:
                _hard_end(cli, f"listening for over {_LISTEN_TIMEOUT_S}s (timeout)")
                state, since = "idle", now
            elif state in ("thinking", "speaking") and now - since > _BUSY_HIDE_S:
                state = "idle"           # long task: hide the visual, keep working
            _read_announcements()
            if (_ann["pending"] and state == "idle" and not rec and not busy and not tts_pending and not playing
                    and not _background.is_set() and not _conv.get("announcing")):
                a, _ann["pending"] = list(_ann["pending"]), []
                _conv["announcing"] = True
                def run_ann(a=a, cli=cli, speak=speak):
                    try:
                        _announce(a, cli, speak)
                    finally:
                        _conv["announcing"] = False
                threading.Thread(target=run_ann, daemon=True, name="athena-announce").start()
            if state != last or now - last_write > 1.0:
                _write(state)
                last, last_write = state, now
        except Exception as e:
            try:
                _write("idle")
                last = "idle"
            except Exception:
                pass
            time.sleep(1.0)
        time.sleep(0.15)


class _Utterances:
    """Energy-gated utterance capture + local Whisper; returns what was said (or None)."""
    def __init__(self):
        self.floor, self.buf, self.speech, self.silent = 300.0, [], 0, 0

    def feed(self, frame):
        import numpy as np
        rms = float(np.sqrt(np.mean(frame.astype(np.float32) ** 2))) if len(frame) else 0.0
        loud = rms > max(500.0, self.floor * 3)
        if not self.buf and not loud:
            self.floor = 0.95 * self.floor + 0.05 * rms
            return None
        self.buf.append(frame.copy())
        self.speech += loud
        self.silent = 0 if loud else self.silent + 1
        n = len(self.buf)                      # 80 ms per frame
        if self.silent >= 4 or n >= 60:        # 0.32 s pause, or 4.8 s max
            buf, speech = self.buf, self.speech
            self.buf, self.speech, self.silent = [], 0, 0
            if speech >= 2:
                return self._text(np.concatenate(buf))
        return None

    def _text(self, audio):
        import wave
        from tools.voice_mode import transcribe_recording
        fd, path = tempfile.mkstemp(suffix=".wav", prefix="athena-bye-")
        os.close(fd)
        try:
            with wave.open(path, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(audio.tobytes())
            return (transcribe_recording(path) or {}).get("transcript", "") or None
        except Exception:
            return None
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass


def _side_listener_loop():
    """While Athena works or speaks a reply, listen only for "Bye Athena" and "Athena, stop"
    (audio is transcribed locally, never stored). Callback-based and closed off-thread so a
    slow macOS audio call can never block it or keep the mic marked busy."""
    import queue
    det = stream = None
    q = queue.Queue(maxsize=50)

    def cb(indata, frames, ti, status):
        try:
            q.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass

    def close(s):
        wf = _WF.get("mod")
        if wf:
            wf.SHARED["side_open"] = True          # stays "busy" until the mic is really released
        def run():
            try:
                s.stop(); s.close()
            except Exception:
                pass
            finally:
                if wf:
                    wf.SHARED["side_open"] = False
        threading.Thread(target=run, daemon=True).start()

    while True:
        wf = _WF.get("mod")
        try:
            cli = _cli()
            done = getattr(cli, "_voice_tts_done", None) if cli else None
            talking = bool(done is not None and not done.is_set())     # Hermes speaking a reply
            active = bool(cli and (getattr(cli, "_agent_running", False) or talking)
                          and not _background.is_set() and not getattr(cli, "_voice_recording", False)
                          and not (wf and wf.SHARED["want_mic"]))
            if active and stream is None:
                import sounddevice as sd
                from tools import wake_word as ww
                det = _Utterances()
                while not q.empty():
                    q.get_nowait()
                if wf:
                    wf.SHARED["side_open"] = True
                stream = sd.InputStream(samplerate=16000, channels=1, dtype="int16", blocksize=1280,
                                        device=ww._input_device(ww.load_wake_word_config()), callback=cb)
                stream.start()
            if not active and stream is not None:
                close(stream); stream = None
            if stream is None:
                time.sleep(0.2)
                continue
            try:
                frame = q.get(timeout=0.3)
            except queue.Empty:
                continue
            text = det.feed(frame)
            if not text:
                continue
            n = _norm(text)
            if re.search(r"\b(?:never|don t|do not)\b", n):
                continue
            if _BYE_ANY.search(n) or (wf and wf.is_bye(text)):
                if getattr(cli, "_agent_running", False):
                    _go_background(cli)
                else:
                    _dismissed.set(); _mute(); _end_conv(cli, "bye heard while talking")
            elif talking:
                command = _spoken_command(text)
                if command:
                    _control(cli, command)
        except Exception as e:
            if wf:
                wf.SHARED["side_open"] = False
            if stream is not None:
                close(stream)
            stream = None
            time.sleep(2.0)


def _WFBYE(text):
    try:
        if _WF.get("mod"):
            return _WF["mod"].is_bye(text)
        import importlib.util
        spec = importlib.util.spec_from_file_location("athena_wakefix_text", os.path.join(os.path.dirname(__file__), "wakefix.py"))
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        _WF["text"] = m
        return m.is_bye(text)
    except Exception:
        return False


def _pre_llm_call(user_message=None, **_kw):
    bye = bool(_BYE.match(_norm(user_message))) or bool(_WFBYE(str(user_message or "")))
    try:   # the model runs in Hermes's gateway process; tell the Terminal process (voice + visual)
        tmp = _REQ + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"ts": time.time(), "bye": bye}, f)
        os.replace(tmp, _REQ)
    except OSError:
        pass
    cli = _cli()
    if bye:
        _dismissed.set()
        if cli is not None:
            _end_conv(cli, "bye request")
        return {"action": "block", "message": "Bye. Call me whenever you need me."}
    if _WF.get("mod") and cli is not None:
        _WF["mod"].note_request(cli, str(user_message or ""))
    return None


def register(ctx) -> None:
    global _started
    if os.environ.get("ATHENA_HUD") != "1":
        return
    ctx.register_hook("pre_llm_call", _pre_llm_call)
    if _IS_GATEWAY:
        return          # voice, visual and wake word live in the Terminal process only
    if not _started:
        _started = True
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("athena_wakefix", os.path.join(os.path.dirname(__file__), "wakefix.py"))
            wf = importlib.util.module_from_spec(spec); spec.loader.exec_module(wf)
            wf.install(_dismissed, _say, _background)
            _WF["mod"] = wf
        except Exception as e:
            pass
        threading.Thread(target=_state_loop, daemon=True, name="athena-state").start()
        threading.Thread(target=_side_listener_loop, daemon=True, name="athena-bye").start()
