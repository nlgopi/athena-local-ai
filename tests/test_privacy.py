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

    def test_finished_job_survives_cancel(self):
        job = dict(n=1, state="ready", stop=threading.Event())
        self.r._JOBS.append(job)
        self.assertIsNone(self.r._cancel_n(1, "voice"))
        self.assertEqual(job["state"], "ready")
        self.assertFalse(job["stop"].is_set())

    def test_late_answer_after_cancel_is_not_saved(self):
        r = self.r
        job = dict(n=1, state="running", text="example", hist=[], started=time.time(),
                   stop=threading.Event())
        r._JOBS.append(job)
        def late(*args, **kwargs):
            r._cancel_n(1, "voice")
            return "late answer"
        with patch.object(r, "_ask_gx10", late), patch.object(r, "_save_answer") as save:
            r._run_job(job)
        save.assert_not_called()
        self.assertEqual(job["state"], "cancelled")
        self.assertNotIn("cancelling", job)

    def test_display_metadata_excludes_custom_alias_and_report(self):
        import sys
        view = Mock()
        view.screens = [Mock(width=800, height=600)]
        spec = importlib.util.spec_from_file_location("display", ROOT / "mac/athena/hud/hud.py")
        hud = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, webview=view):
            spec.loader.exec_module(hud)
        r = self.r
        r._conf = lambda key, default: "on" if key in ("SAVE_RESULTS", "BACKGROUND") else default
        for n, model in enumerate(["custom-alias", "qwen99:99b", "qwen3.6:35b-a3b"], 1):
            job = dict(id=str(n), n=n, kind="answer", title="GX10 answer", text="sample request",
                       hist=[], state="running", started=time.time(), stop=threading.Event())
            r._JOBS.append(job)
            reply = Mock()
            reply.readline.side_effect = [json.dumps(dict(model=model, message={"content":"sample answer"},
                                                          done=True)).encode(), b""]
            with patch.object(r._http, "open", return_value=reply):
                r._run_job(job)
            self.assertEqual(job["state"], "ready")
        cards = hud._jobs()
        self.assertEqual([j["model"] for j in cards], ["qwen3.6:35b-a3b", None, None])
        for field in ("path", "text", "summary", "title"):
            self.assertFalse(any(field in card for card in cards))
        self.assertNotIn("custom-alias", Path(r._JOBS_FILE).read_text())

    def test_full_queue_never_evicts_active_work(self):
        r = self.r
        r._JOBS.extend(dict(n=n, state="queued") for n in range(1, 31))
        self.assertIn("full", r._start_bg("sample", [], 10, "GX10 answer", "answer"))
        self.assertEqual([j["n"] for j in r._JOBS], list(range(1, 31)))

    def test_older_running_job_stays_visible(self):
        r = self.r
        r._JOBS.append(dict(n=1, state="running"))
        r._JOBS.extend(dict(n=n, state="done") for n in range(2, 18))
        r._save_jobs()
        jobs = json.loads(Path(r._JOBS_FILE).read_text())["jobs"]
        self.assertEqual(len(jobs), 12)
        self.assertEqual(jobs[0]["n"], 1)
        self.assertEqual(jobs[-1]["n"], 17)

    def test_failed_status_update_leaves_no_new_file(self):
        r = self.r
        root = Path(r._JOBS_FILE).parent
        before = set(root.iterdir())
        with patch.object(r.os, "replace", side_effect=OSError):
            r._save_jobs()
        self.assertEqual(set(root.iterdir()), before)

    def test_parallel_status_writes_are_private(self):
        from concurrent.futures import ThreadPoolExecutor
        r = self.r
        r._JOBS.append(dict(n=2, state="running", text="sample request"))
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda _: r._save_jobs(), range(24)))
        path = Path(r._JOBS_FILE)
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        self.assertEqual(json.loads(path.read_text())["jobs"][0]["n"], 2)
        self.assertNotIn("sample request", path.read_text())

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
