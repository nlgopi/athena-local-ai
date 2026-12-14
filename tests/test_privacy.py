"""Offline checks. No running assistant or external service required."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]


class Privacy(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = patch.dict(os.environ, HOME=home.name)
        env.start()
        self.addCleanup(env.stop)
        self.home = Path(home.name)
        self.base = self.home / "athena-clean"
        (self.base / "run").mkdir(parents=True)
        self.conf = self.base / "athena.conf"
        self.conf.write_text((ROOT / "athena.conf.example").read_text())
        spec = importlib.util.spec_from_file_location("router", ROOT / "hermes/plugins/gx10_router/__init__.py")
        self.r = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.r)

    def load(self):
        return subprocess.run(["bash", "-ec", 'source mac/athena/lib/load-conf.sh; echo "$WAKE_WORD|$HERMES_HOME"'],
                              env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"}, cwd=ROOT,
                              capture_output=True, text=True)

    def test_config_roundtrip(self):
        result = self.load()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), f"hey athena|{self.base}/hermes")

    def test_config_rejects_unknown_duplicate_and_shell_syntax(self):
        for line in ('UNLISTED=1', 'VOICE=first\nVOICE=second', 'VOICE=$(touch "$HOME/marker")',
                     'VOICE=invalid;exit 0', 'TTS_BIND=0.0.0.0', 'GX10_PORT=65536', 'PATH=/tmp'):
            with self.subTest(line=line):
                self.conf.write_text(line + "\n")
                self.assertNotEqual(self.load().returncode, 0)
                self.assertFalse((self.home / "marker").exists())

    def test_tool_hook_denies_even_if_routing_off(self):
        self.conf.write_text("MAC_ONLY=on\n")
        ctx = Mock()
        self.r.register(ctx)
        hooks = dict(c.args for c in ctx.register_hook.call_args_list)
        for tool in ("terminal", "write_file", "delegate_task", "unknown"):
            self.assertEqual(hooks["pre_tool_call"](tool_name=tool, args={})["action"], "block")

    def test_plan_is_plain_reply_and_leaves_no_prompt_files(self):
        r = self.r
        r.decide = lambda *_: ("MAC_GX10", "test", 0)
        r._reachable = lambda: True
        r._ask_gx10 = Mock(return_value="review only\x1b")
        result = r._pre_llm_call("private question")
        self.assertEqual(result, {"action": "block", "message": "review only"})
        self.assertFalse(r._JOBS)
        self.assertEqual(r._save_answer("private answer"), "")
        for p in self.base.rglob("*"):
            if p.is_file():
                self.assertNotIn("private", p.read_text())
                self.assertNotIn("review only", p.read_text())

    def test_only_current_turn_goes_to_gx10(self):
        r = self.r
        reply = Mock()
        reply.readline.side_effect = [b'{"message":{"content":"answer"},"done":true}', b""]
        with patch.object(r._http, "open", return_value=reply) as call:
            self.assertEqual(r._ask_gx10("current", [{"role":"user","content":"old"}], "system", show=False), "answer")
            body = json.loads(call.call_args.args[0].data)
            self.assertEqual([m["content"] for m in body["messages"]], ["system", "current"])

    def test_voice_state_omits_request(self):
        spec = importlib.util.spec_from_file_location("hud", ROOT / "hermes/plugins/athena_hud/__init__.py")
        hud = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hud)
        with patch.object(hud, "_cli", return_value=None):
            hud._pre_llm_call("private question")
        state = json.loads((self.base / "run/last_request.json").read_text())
        self.assertEqual(set(state), {"ts", "bye"})
        self.assertFalse((self.base / "logs").exists())

    def test_background_requires_consent(self):
        self.conf.write_text("BACKGROUND=on\nSAVE_RESULTS=off\n")
        r = self.r
        r.decide = lambda *_: ("GX10", "test", 0)
        r._reachable = lambda: True
        r._ask_gx10 = Mock(return_value="display only")
        self.assertEqual(r._route("question")["message"], "display only")
        self.assertFalse(r._JOBS)
        self.assertFalse((self.base / "results").exists())

    def test_oversized_response_is_closed(self):
        reply = Mock()
        reply.readline.return_value = b"a" * 131073
        with patch.object(self.r._http, "open", return_value=reply):
            with self.assertRaises(ValueError):
                self.r._ask_gx10("query", [], "system")
        reply.close.assert_called_once()

    def test_speech_service_rejects_browser_and_invalid_sizes(self):
        spec = importlib.util.spec_from_file_location("voice", ROOT / "mac/athena/kokoro_server.py")
        voice = importlib.util.module_from_spec(spec)
        with patch.dict("sys.modules", {"numpy": Mock(), "kokoro_onnx": Mock()}):
            spec.loader.exec_module(voice)
        self.assertEqual(voice.BIND, "127.0.0.1")
        for headers, status in [
            ({"Origin": "https://example.org"}, 403),
            ({"Host": "example.org"}, 403),
            ({"Content-Length": "-1"}, 413),
            ({"Content-Length": "32769"}, 413),
            ({"Transfer-Encoding": "chunked"}, 413),
        ]:
            with self.subTest(headers=headers):
                handler = Mock()
                handler.headers = {"Host": f"127.0.0.1:{voice.PORT}", "Content-Length": "10", **headers}
                voice.H.do_POST(handler)
                self.assertEqual(handler._send.call_args.args[0], status)
                handler.rfile.read.assert_not_called()

    def test_private_address_only(self):
        self.conf.write_text("GX10_HOST=example.org\n")
        with self.assertRaises(ValueError):
            self.r._gx()

    def test_opt_in_jobs_and_scoped_expiry(self):
        r = self.r
        self.conf.write_text("SAVE_RESULTS=on\nBACKGROUND=on\n")
        r._ask_gx10 = Mock(return_value="answer")
        job = dict(id="sample", n=1, kind="answer", title="GX10 answer", text="private request",
                   hist=[], started=time.time(), stop=threading.Event())
        r._JOBS.append(job)
        r._run_job(job)
        target = Path(job["path"])
        self.assertEqual(target.read_text(), "answer")
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("text", job)
        for p in (self.base / "run").iterdir():
            self.assertNotIn("private request", p.read_text())
        unrelated = target.parent / "notes.txt"
        unrelated.touch()
        link = target.parent / "athena-job-link.txt"
        link.symlink_to(unrelated)
        for f in [target, unrelated]:
            os.utime(f, (1, 1))
        r._expire_results()
        self.assertFalse(target.exists())
        self.assertTrue(unrelated.exists())
        self.assertTrue(link.is_symlink())


if __name__ == "__main__":
    unittest.main()
