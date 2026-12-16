"""Use disposable answers, mock player handles and synthetic speech transcripts."""
import importlib.util
import os
from pathlib import Path
import signal
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Playback(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, HOME=folder.name)
        env.start()
        self.addCleanup(env.stop)
        self.r = load("router", "hermes/plugins/gx10_router/__init__.py")
        self.h = load("hud", "hermes/plugins/athena_hud/__init__.py")
        self.root = Path(folder.name)
        Path(self.r._JOBS_FILE).parent.mkdir(parents=True)
        Path(self.r._CONF).write_text("SAVE_RESULTS=on\n")
        self.r._routing_off = lambda: False
        self.r.decide = Mock(side_effect=AssertionError("unexpected model call"))
        for n in [1, 2]:
            path = self.r._save_answer(f"Report {n}.\n```\ncode sample\n```\nEnd.")
            self.r._JOBS.append(dict(n=n, title="GX10 answer", stop=threading.Event(), state="ready",
                                     path=path, finished=time.time() - n))

    def reply(self, text):
        return self.r._route(text)["message"]

    def test_selection(self):
        self.assertEqual(self.reply("Read the full report for job two."), "Job 2. Report 2. Code omitted from speech. End.")
        self.assertTrue(self.reply("Read the latest report").startswith("Job 1."))
        self.assertTrue(self.reply("Read report 2").startswith("Job 2."))
        self.assertNotIn("Report 1.", Path(self.r._JOBS_FILE).read_text())

    def test_no_guess(self):
        for phrase in ["Read the report", "Read report 1 or 2", "Read report 1.2", "read report for job -2"]:
            self.assertIn("Which job", self.reply(phrase))
        self.assertNotIn("Report 1.", self.reply("Do not read job 1"))
        self.assertTrue(all(j["state"] == "ready" for j in self.r._JOBS))

    def test_disabled_and_expired(self):
        first = Path(self.r._JOBS[0]["path"])
        os.utime(first, (1, 1))
        self.assertIn("expired", self.reply("Read report 1"))
        Path(self.r._CONF).write_text("SAVE_RESULTS=off\n")
        self.assertIn("disabled", self.reply("Read report 2"))

    def test_no_unrelated_files(self):
        job = self.r._JOBS[0]
        other = self.root / "athena-job-other.txt"
        other.write_text("not a report")
        target = Path(job["path"])
        target.unlink()
        target.symlink_to(other)
        self.assertIsNone(self.r._saved_report(job))
        job["path"] = str(other)
        self.assertIsNone(self.r._saved_report(job))

    def test_pause_resume_and_interrupt(self):
        player = Mock()
        player.poll.return_value = None
        cli = Mock()
        with patch.object(self.h, "_player", return_value=player), patch.object(self.h, "_mute") as cut:
            self.h._control(cli, "pause")
            player.send_signal.assert_called_once_with(signal.SIGSTOP)
            self.h._control(cli, "resume")
            player.send_signal.assert_called_with(signal.SIGCONT)
            self.h._control(cli, "interrupt")
            self.h._control(cli, "mute")
            self.assertFalse(cli._voice_tts)
            self.h._control(cli, "unmute")
            self.assertTrue(cli._voice_tts)
            self.assertEqual(cut.call_count, 2)
        self.assertFalse(any(j["stop"].is_set() for j in self.r._JOBS))

    def test_control_channel(self):
        with patch.dict(sys.modules, {"webview": Mock()}):
            display = load("display", "mac/athena/hud/hud.py")
        with patch.object(display, "_read", return_value=dict(session=0, state="speaking")):
            api = display.Api()
            self.assertFalse(api.playback("cancel"))
            self.assertTrue(api.playback("pause"))
        folder = self.h._control_dir
        (folder / "1-0-mute.cmd").touch()
        (folder / f"{time.time_ns()}-1-stop.cmd").touch()
        with patch.object(self.h, "_control") as control:
            cli = Mock()
            self.h._controls(cli)
            self.h._controls(cli)
            control.assert_called_once_with(cli, "pause")

    def test_command_boundaries(self):
        for phrase in ["do not stop", "don't stop talking", "never pause", "pause job 2", "cancel job three"]:
            self.assertIsNone(self.h._spoken_command(phrase))
        self.assertEqual(self.h._spoken_command("Athena, stand by."), "stop")
        self.assertEqual(self.h._spoken_command("Athena, stop."), "interrupt")
