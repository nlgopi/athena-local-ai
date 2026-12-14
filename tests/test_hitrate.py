"""Exercise the optional benchmark without sound hardware or model downloads."""
import ast
from contextlib import redirect_stdout
import importlib.util
import io
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

SCRIPT = Path(__file__).resolve().parents[1] / "optional-tests/hitrate.py"
spec = importlib.util.spec_from_file_location("hitrate", SCRIPT)
suite = importlib.util.module_from_spec(spec)
spec.loader.exec_module(suite)


class SyntheticWakeTest(unittest.TestCase):
    def test_no_recording_or_file_output_apis(self):
        tree = ast.parse(SCRIPT.read_text())
        banned = {"sounddevice", "pyaudio", "subprocess", "tempfile", "wave"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertFalse(banned.intersection(a.name.split(".")[0] for a in node.names))
            if isinstance(node, ast.ImportFrom):
                self.assertNotIn((node.module or "").split(".")[0], banned)
            if isinstance(node, ast.Call):
                name = getattr(node.func, "id", getattr(node.func, "attr", ""))
                self.assertNotIn(name, {"open", "write_bytes", "write_text", "InputStream", "rec"})

    def test_summary_has_only_counts(self):
        output = io.StringIO()
        with redirect_stdout(output):
            suite.summarize(lambda text, voice, volume: (text in suite.POS, True, False))
        self.assertEqual(output.getvalue().splitlines(), [
            "builtin: 20/20 wakes, 0/6 false wakes",
            "whisper: 20/20 wakes, 6/6 false wakes",
            "whisper_preroll: 0/20 wakes, 0/6 false wakes",
        ])

    def test_synthetic_wav_stays_in_memory(self):
        with patch.object(suite, "HTTPConnection") as client:
            conn = client.return_value
            wav = conn.getresponse.return_value
            wav.status = 200
            wav.getheader.return_value = "audio/wav"
            wav.read.return_value = b"synthetic audio"
            with suite.synthesize("Hey Athena.", "af_heart") as stream:
                self.assertEqual(stream.read(), b"synthetic audio")
            client.assert_called_once_with("127.0.0.1", 8880, timeout=60)
            conn.close.assert_called_once()
            wav.status = 302
            with self.assertRaises(RuntimeError):
                suite.synthesize("Hey Athena.", "af_heart")
            self.assertEqual(conn.close.call_count, 2)

    def test_transcript_is_never_printed(self):
        model, samples = Mock(), Mock()
        model.transcribe.return_value = ([Mock(text="private phrase")], None)
        samples.astype.return_value = 1.0
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertTrue(suite.detected(samples, model, lambda text: ""))
        self.assertEqual(output.getvalue(), "")
