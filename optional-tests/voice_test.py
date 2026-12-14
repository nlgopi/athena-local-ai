# OPTIONAL. Needs a running Athena. Audio clips are not in this repository.
# See optional-tests/README.md. Not run by install or by CI.
import json, subprocess, sys, os, time, wave
os.umask(0o077)
os.environ["HERMES_HOME"] = os.path.expanduser("~/athena-clean/hermes")
sys.path.insert(0, os.path.expanduser("~/.hermes/hermes-agent")); os.chdir(os.path.expanduser("~/.hermes/hermes-agent"))
import numpy as np
from tools.tts_tool import text_to_speech_tool
from tools import wake_word as ww
from tools.voice_mode import transcribe_recording
T = os.path.expanduser("~/athena-clean/tests")
os.makedirs(T, exist_ok=True)
def tts(text, name):
    t=time.time(); r = json.loads(text_to_speech_tool(text=text, output_path=f"{T}/{name}.mp3"))
    p = (r.get("file_paths") or [r.get("file_path")])[0]
    print(f"TTS {name}: success={r.get('success')} file={p} in {time.time()-t:.1f}s", r.get("error",""))
    wav=f"{T}/{name}_16k.wav"; subprocess.run(["ffmpeg","-y","-loglevel","error","-i",p,"-ar","16000","-ac","1",wav],check=True); return p, wav
def wake(wav):
    cfg = ww.load_wake_word_config(); eng = ww._build_engine(cfg)
    with wave.open(wav) as w: a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    a = np.concatenate([np.zeros(8000,np.int16), a, np.zeros(16000,np.int16)])
    for i in range(0, len(a)-1280, 1280):
        if eng.process(a[i:i+1280]): return True, eng.last_match
    return False, None
p1, w1 = tts("Hey Athena. What time is it right now?", "wake_positive")
p2, w2 = tts("Good morning. What is the weather like today?", "wake_negative")
print("WAKE positive ->", wake(w1)); print("WAKE negative ->", wake(w2))
t=time.time(); r = transcribe_recording(w1); print(f"STT ({time.time()-t:.1f}s):", r.get("transcript") or r)
p3,_ = tts("Hello the user. This is Athena. My voice is working on your Mac mini.", "speaker_test")
print("speaker play rc:", subprocess.run(["afplay", p3]).returncode)
