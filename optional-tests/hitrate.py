"""Compare wake detectors on synthetic audio without opening a microphone."""
from http.client import HTTPConnection
from io import BytesIO
import os
from pathlib import Path
import sys
from urllib.parse import urlencode

VOICES = ["am_adam", "am_michael", "bm_george", "bm_lewis", "af_bella", "bf_emma", "am_eric", "af_nicole", "am_echo", "bf_isabella"]
POS = ["Hey Athena.", "Hey Athena, what time is it?"]
NEG = ["Hey, what time is it?", "We looked at the dashboard and then the numbers dropped.",
       "I think Athena mentioned that earlier in the meeting.", "Hello there, can you hear me?",
       "Let's put this on page duty.", "Hey Tina, are you coming tonight?"]


def examples():
    for text in POS:
        for i, voice in enumerate(VOICES):
            yield True, text, voice, 0.5 if i % 2 else 1.0
    for i, text in enumerate(NEG):
        yield False, text, VOICES[(i * 3) % len(VOICES)], 0.5 if i % 2 else 1.0


def synthesize(text, voice):
    # Direct loopback connection. Only fixed test phrases reach the local server.
    conn = HTTPConnection("127.0.0.1", 8880, timeout=60)
    try:
        conn.request("POST", "/tts?" + urlencode({"voice": voice}),
                     body=text.encode(), headers={"Content-Type": "text/plain"})
        response = conn.getresponse()
        if response.status != 200 or response.getheader("Content-Type") != "audio/wav":
            raise RuntimeError("Expected a WAV from the local Athena voice server")
        data = response.read(4_000_001)
        if len(data) > 4_000_000:
            raise ValueError("Unexpectedly large voice response")
        return BytesIO(data)
    finally:
        conn.close()


def segments(a, preroll):
    """Compare the wake detector with and without a short pre-roll."""
    import numpy as np
    floor, cur, speech, silent, pre, out = 150.0, [], 0, 0, [], []
    for k in range(0, len(a) - 1279, 1280):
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


def detected(samples, model, match):
    pieces, _ = model.transcribe(samples.astype("float32") / 32768.0, language="en")
    return match(" ".join(piece.text for piece in pieces)) is not None


def summarize(score):
    counts = [[0, 0] for _ in range(3)]
    totals = [0, 0]
    for positive, text, voice, volume in examples():
        group = 0 if positive else 1
        totals[group] += 1
        for count, hit in zip(counts, score(text, voice, volume)):
            count[group] += int(bool(hit))
    for name, (hits, false) in zip(("builtin", "whisper", "whisper_preroll"), counts):
        print(f"{name}: {hits}/{totals[0]} wakes, {false}/{totals[1]} false wakes")


def main():
    import numpy as np
    from faster_whisper import WhisperModel
    from faster_whisper.audio import decode_audio

    os.environ["HERMES_HOME"] = str(Path.home() / "athena-clean/hermes")
    sys.path.insert(0, str(Path.home() / ".hermes/hermes-agent"))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hermes/plugins/athena_hud"))
    from tools import wake_word
    from wakefix import match_wake

    model = WhisperModel("small", device="cpu", compute_type="int8", local_files_only=True)
    engine = wake_word._build_engine(wake_word.load_wake_word_config())

    def score(text, voice, volume):
        with synthesize(text, voice) as clip:
            audio = decode_audio(clip, sampling_rate=16000)
        samples = (np.clip(audio * volume, -1, 1) * 32767).astype(np.int16)
        samples = np.pad(samples, (16000, 24000))
        engine.reset()
        builtin = any(engine.process(samples[k:k + 1280])
                      for k in range(0, len(samples) - 1279, 1280))
        return (builtin, *(any(detected(chunk, model, match_wake)
                               for chunk in segments(samples, pre)) for pre in (False, True)))

    summarize(score)


if __name__ == "__main__":
    main()
