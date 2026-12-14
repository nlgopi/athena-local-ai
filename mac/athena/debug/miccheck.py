"""Show microphone levels in memory. No recording or transcription."""
import math
import sys

import sounddevice as sd


def main():
    seconds = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    if not 1 <= seconds <= 60:
        raise SystemExit("Choose between 1 and 60 seconds.")
    with sd.InputStream(channels=1, dtype="float32") as stream:
        frames = int(stream.samplerate / 10)
        for second in range(seconds):
            peak = 0.0
            for _ in range(10):
                samples, _ = stream.read(frames)
                peak = max(peak, float(abs(samples).max()))
            level = 20 * math.log10(max(peak, 0.000001))
            print(f"Second {second + 1:2d}  peak {level:6.1f} dBFS", flush=True)


if __name__ == "__main__":
    main()
