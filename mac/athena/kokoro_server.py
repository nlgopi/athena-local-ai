#!/usr/bin/env python3
"""Athena's local voice (Kokoro TTS) as a tiny server on 127.0.0.1.

Voice, speed and port come from ~/athena-clean/athena.conf on every request, so
changing that file changes Athena's voice immediately (no restart needed).
The port is read when the server starts (TTS_PORT, or ATHENA_TTS_PORT).
"""
from pathlib import Path
import io, json, os, sys, threading, wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import numpy as np
from kokoro_onnx import Kokoro

HOME = os.path.expanduser("~/athena-clean")
CONF = os.path.join(HOME, "athena.conf")
MODEL = os.path.join(HOME, "kokoro", "kokoro-v1.0.onnx")
VOICES = os.path.join(HOME, "kokoro", "voices-v1.0.bin")

def read_conf():
    conf = {"VOICE": "af_heart", "SPEED": "1.0", "TTS_PORT": "8880", "TTS_BIND": "127.0.0.1"}
    try:
        for line in Path(CONF).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                v = v.split("#")[0].strip().strip('"').strip("'")
                conf[k.strip().upper()] = v
    except FileNotFoundError:
        pass
    return conf

_boot = read_conf()
PORT = int(os.environ.get("ATHENA_TTS_PORT", _boot.get("TTS_PORT", "8880")))
BIND = "127.0.0.1"
kokoro = Kokoro(MODEL, VOICES)
lock = threading.Lock()

def lang_for(voice):
    return {"a": "en-us", "b": "en-gb"}.get(voice[:1], "en-us")

def synth(text, voice=None, speed=None):
    conf = read_conf()
    voice = voice or conf.get("VOICE", "af_heart")
    try:
        speed = float(speed or conf.get("SPEED", "1.0"))
    except ValueError:
        speed = 1.0
    if not 0.5 <= speed <= 2.0:
        speed = 1.0
    if voice not in kokoro.get_voices():
        voice = "af_heart"
    with lock:
        samples, sr = kokoro.create(text, voice=voice, speed=speed, lang=lang_for(voice))
    pcm = (np.clip(samples, -1, 1) * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm.tobytes())
    return buf.getvalue()

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def _send(self, code, body, ctype):
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        p = urlparse(self.path).path
        if p == "/health":
            self._send(200, b"ok", "text/plain")
        elif p == "/voices":
            self._send(200, json.dumps(sorted(kokoro.get_voices())).encode(), "application/json")
        else:
            self._send(404, b"not found", "text/plain")
    def do_POST(self):
        if self.headers.get("Origin") or self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
            return self._send(403, b"local clients only", "text/plain")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if not 0 < length <= 32768 or self.headers.get("Transfer-Encoding"):
            return self._send(413, b"invalid size", "text/plain")
        self.connection.settimeout(10)
        u = urlparse(self.path)
        if u.path != "/tts":
            return self._send(404, b"not found", "text/plain")
        q = parse_qs(u.query)
        text = self.rfile.read(length).decode("utf-8", "replace").strip()
        if not text:
            return self._send(400, b"empty text", "text/plain")
        try:
            wav = synth(text, (q.get("voice") or [None])[0], (q.get("speed") or [None])[0])
            self._send(200, wav, "audio/wav")
        except Exception as e:
            self._send(500, b"speech failed", "text/plain")

if __name__ == "__main__":
    if len(sys.argv) == 3:  # direct mode: kokoro_server.py in.txt out.wav
        open(sys.argv[2], "wb").write(synth(open(sys.argv[1], encoding="utf-8").read()))
        sys.exit(0)
    print(f"Athena voice server on {BIND}:{PORT}", flush=True)
    ThreadingHTTPServer((BIND, PORT), H).serve_forever()
