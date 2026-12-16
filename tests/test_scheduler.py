"""Synthetic jobs only. Never start a real gateway or contact a model."""
import importlib.util
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

ROUTER = Path(__file__).resolve().parents[1] / "hermes/plugins/gx10_router/__init__.py"


class Scheduler(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = patch.dict(os.environ, HOME=tmp.name)
        home.start()
        self.addCleanup(home.stop)
        spec = importlib.util.spec_from_file_location("scheduler", ROUTER)
        self.r = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.r)
        self.file = Path(self.r._JOBS_FILE)
        self.file.parent.mkdir(parents=True)
        Path(self.r._CONF).write_text("SAVE_RESULTS=on\nBACKGROUND=on\nGX10_PARALLEL=2\n")

    def submit(self, prompt):
        return self.r._start_bg(prompt, [], 30, "GX10 answer", "answer")

    def test_slots_and_fairness(self):
        for prompt in ["slow", "one sentence", "briefly", "short answer"]:
            self.submit(prompt)
        self.assertEqual([j["n"] for j in self.r._claim()], [2, 3])
        self.assertFalse(self.r._claim())
        self.r._JOBS[1]["state"] = "done"
        self.assertEqual(self.r._claim()[0]["n"], 1)

    def test_old_jobs_and_no_snapshot_side_effects(self):
        self.submit("slow")
        self.submit("briefly")
        for _ in range(5):
            self.r._save_jobs()
        self.assertEqual(self.r._JOBS[0].get("passed", 0), 0)
        self.r._JOBS[0]["created"] = time.time() - 31
        self.assertEqual(self.r._claim()[0]["n"], 1)

    def test_concurrent_claims(self):
        with ThreadPoolExecutor(5) as pool:
            list(pool.map(self.submit, ["sample"] * 12))
            batches = list(pool.map(lambda _: self.r._claim(), range(8)))
        self.assertEqual(sum(map(len, batches)), 2)
        self.assertEqual(len(set(j["n"] for j in self.r._JOBS)), 12)

    def test_restart_no_replay(self):
        r = self.r
        for _ in range(3):
            self.submit("private content")
        r._claim()
        r._cancel_n(1, "test")
        self.assertNotIn("private content", self.file.read_text())
        r._JOBS.clear()
        r._NEXT["n"] = 0
        r._restore_jobs()
        self.assertEqual([j["state"] for j in r._JOBS], ["cancelled", "interrupted", "interrupted"])
        self.assertFalse(r._claim())
        self.assertIn("Job 4", self.submit("new"))

    def test_no_start_if_checkpoint_fails(self):
        with patch.object(self.r.os, "replace", side_effect=OSError):
            self.assertIn("not started", self.submit("sample"))
        self.assertFalse(self.r._claim())

    def test_default_limit(self):
        Path(self.r._CONF).write_text("")
        self.assertEqual(self.r._capacity(), 1)
        Path(self.r._CONF).write_text("GX10_PARALLEL=5\nMAX_JOBS=2\n")
        self.assertEqual(self.r._capacity(), 2)
