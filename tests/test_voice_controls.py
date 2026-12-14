"""Synthetic commands only. No audio devices, models or network access."""
import importlib.util
from pathlib import Path
import threading
import unittest
from unittest.mock import Mock, patch

PLUGINS = Path(__file__).resolve().parents[1] / "hermes" / "plugins"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, PLUGINS / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class VoiceControls(unittest.TestCase):
    def setUp(self):
        self.wake = load("wake", "athena_hud/wakefix.py")
        self.router = load("router", "gx10_router/__init__.py")
        self.router._routing_off = lambda: False
        self.router._save_jobs = Mock()
        self.router.decide = Mock(side_effect=AssertionError("Unexpected model request"))
        self.router._JOBS[:] = [
            dict(n=n, state=state, title="Sample", summary=f"Result {n}", stop=threading.Event())
            for n, state in [(1, "ready"), (2, "ready"), (3, "queued"), (4, "running")]
        ]

    def test_no_implicit_destination(self):
        with patch.object(self.router, "_conf_raw", side_effect=lambda key, default: default), \
                patch.object(self.router.socket, "create_connection") as connect:
            self.assertFalse(self.router._reachable())
            connect.assert_not_called()

    def test_command_boundary(self):
        for command in ("stop", "What is 9 + 8?", "Read job #1.", "Check V2.1"):
            self.assertEqual(self.wake.match_wake("Hey Athena, " + command), command)
        self.assertEqual(self.wake.match_wake("Athena!"), "")
        self.assertEqual(self.wake.pending_command("stop", True), "stop")
        self.assertIsNone(self.wake.pending_command("cancel job 3", False))
        for phrase in ("Hey Tina", "Someone mentioned Athena", "Athena2"):
            self.assertIsNone(self.wake.match_wake(phrase))

    def test_select_exact_result(self):
        for phrase in ("read job 1", "read job one", "read job number one"):
            cmd = self.wake.match_wake("Hey Athena, " + phrase)
            self.assertEqual(self.router._route(cmd)["message"], "Result 1")
        self.assertEqual(self.router._JOBS[1]["state"], "ready")

    def test_ambiguous_commands_have_no_side_effects(self):
        for phrase in ("read job", "cancel", "cancel it", "cancel all jobs", "cancel job -3",
                       "cancel job 3.4", "cancel job 3 or 4", "read job 1 and 2"):
            self.assertIn("Which job", self.router._route(phrase)["message"])
        self.router._save_jobs.assert_not_called()
        self.assertFalse(any(j["stop"].is_set() for j in self.router._JOBS))

    def test_targeted_cancel(self):
        self.assertIn("Cancelled job 3", self.router._route("cancel job three")["message"])
        self.assertFalse(self.router._JOBS[3]["stop"].is_set())
        self.assertIn("requested", self.router._route("cancel job 4")["message"])

    def test_acknowledgement_skips_completed_and_superseded_requests(self):
        w = self.wake
        w.SHARED.update(in_conv=True, last_req=("sample", 2))
        w._ns.update(dismissed=threading.Event(), background=threading.Event())
        cli = Mock(_agent_running=False, _voice_tts_done=None)
        with patch.object(w.time, "sleep"), patch.object(w, "speaking", return_value=False), \
                patch.object(w, "play") as play:
            w._acknowledge(cli, 2)
            cli._agent_running = True
            w._acknowledge(cli, 1)
            play.assert_not_called()
            w._acknowledge(cli, 2)
            play.assert_called_once()
