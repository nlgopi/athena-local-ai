# OPTIONAL. Needs a running Athena. Audio clips are not in this repository.
# See optional-tests/README.md. Not run by install or by CI.
"""Wake-word hit-rate test: plays generated clips through the speaker, records the default mic,
then runs the wake detectors offline on the same recording (built-in engine, Whisper without
pre-roll, Whisper with pre-roll). Run with Hermes's python; Athena must be stopped."""
import json, os, subprocess, sys, tempfile, threading, time, wave, urllib.request
os.umask(0o077)
os.environ["HERMES_HOME"] = os.path.expanduser("~/athena-clean/hermes")
sys.path.insert(0, os.path.expanduser("~/.hermes/hermes-agent"))
import numpy as np, sounddevice as sd
import importlib.util
spec = importlib.util.spec_from_file_location("wf", os.path.expanduser("~/athena-clean/hermes/plugins/athena_hud/wakefix.py"))
wf = importlib.util.module_from_spec(spec); spec.loader.exec_module(wf)
from tools import wake_word as ww
from tools.voice_mode import transcribe_recording

OUT = os.path.expanduser("~/athena-clean/tests/hitrate"); os.makedirs(OUT, exist_ok=True)
VOICES = ["am_adam", "am_michael", "bm_george", "bm_lewis", "af_bella", "bf_emma", "am_eric", "af_nicole", "am_echo", "bf_isabella"]
POS = ["Hey Athena.", "Hey Athena, what time is it?"]
NEG = ["Hey, what time is it?", "We looked at the dashboard and then the numbers dropped.",
       "I think Athena mentioned that earlier in the meeting.", "Hello there, can you hear me?",
       "Let's put this on page duty.", "Hey Tina, are you coming tonight?"]

def tts(text, voice, path):
    req = urllib.request.Request(f"http://127.0.0.1:8880/tts?voice={voice}", data=text.encode(), headers={"Content-Type": "text/plain"})
    open(path, "wb").write(urllib.request.urlopen(req, timeout=60).read())

clips = []
for i in range(20):
    v = VOICES[i % len(VOICES)]; t = POS[(i // 10) % 2]; vol = 1.0 if i % 2 == 0 else 0.5
    clips.append(dict(kind="pos", text=t, voice=v, vol=vol))
for i, t in enumerate(NEG):
    clips.append(dict(kind="neg", text=t, voice=VOICES[(i * 3) % len(VOICES)], vol=1.0 if i % 2 == 0 else 0.5))
for i, c in enumerate(clips):
    c["wav"] = os.path.join(OUT, f"clip{i:02d}.wav"); tts(c["text"], c["voice"], c["wav"])
print("mic:", sd.query_devices(kind="input")["name"], flush=True)

buf = []
def cb(indata, frames, ti, status): buf.append(indata[:, 0].copy())
n = lambda: sum(len(b) for b in buf)
with sd.InputStream(samplerate=16000, channels=1, dtype="int16", blocksize=1280, callback=cb):
    time.sleep(2.0)
    for c in clips:
        c["start"] = n(); subprocess.run(["afplay", "-v", str(c["vol"]), c["wav"]]); c["end"] = n()
        time.sleep(2.5)
audio = np.concatenate(buf)
with wave.open(os.path.join(OUT, "session.wav"), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(audio.tobytes())
print("recorded", len(audio) / 16000, "s; peak rms per clip:", flush=True)

def transcribe(a):
    fd, p = tempfile.mkstemp(suffix=".wav"); os.close(fd)
    with wave.open(p, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(a.tobytes())
    t = (transcribe_recording(p) or {}).get("transcript", ""); os.unlink(p); return t

def segments(a, preroll):
    """Same utterance logic as HybridWake.process."""
    floor, cur, speech, silent, pre, out = 150.0, [], 0, 0, [], []
    for k in range(0, len(a) - 1280, 1280):
        f = a[k:k + 1280]; rms = float(np.sqrt(np.mean(f.astype(np.float32) ** 2)))
        loud = rms > max(300.0, floor * 3)
        if not cur and not loud:
            floor = 0.97 * floor + 0.03 * rms; pre = (pre + [f])[-5:]; continue
        if not cur and preroll:
            cur = list(pre)
        cur.append(f); speech += loud; silent = 0 if loud else silent + 1
        if silent >= 10 or len(cur) >= 100:
            if speech >= 3: out.append(np.concatenate(cur))
            cur, speech, silent = [], 0, 0
    if cur and speech >= 3: out.append(np.concatenate(cur))
    return out

cfg = ww.load_wake_word_config()
eng = ww._build_engine(cfg)
res = {"builtin": [0, 0], "whisper": [0, 0], "whisper_preroll": [0, 0]}
rows = []
for c in clips:
    a = audio[max(0, c["start"] - 16000): c["end"] + 24000]
    rms = int(max(np.sqrt(np.mean(a[k:k+1280].astype(np.float32) ** 2)) for k in range(0, len(a) - 1280, 1280)))
    eng.reset(); bi = any(eng.process(a[k:k + 1280]) for k in range(0, len(a) - 1280, 1280))
    r = {"kind": c["kind"], "voice": c["voice"], "vol": c["vol"], "text": c["text"], "peak_rms": rms, "builtin": bi}
    for name, pr in (("whisper", False), ("whisper_preroll", True)):
        texts = [transcribe(s) for s in segments(a, pr)]
        r[name] = any(wf.match_wake(t) is not None for t in texts); r[name + "_heard"] = texts
    for name in res:
        if r[name]: res[name][0 if c["kind"] == "pos" else 1] += 1
    rows.append(r); print(json.dumps(r), flush=True)
npos = sum(c["kind"] == "pos" for c in clips); nneg = len(clips) - npos
print(f"\nSUMMARY ({npos} wake clips, {nneg} non-wake clips)")
for name, (hit, fa) in res.items():
    print(f"  {name:16s} woke on {hit}/{npos} wake clips; false wakes {fa}/{nneg}")
json.dump(rows, open(os.path.join(OUT, "results.json"), "w"), indent=1)
