"""Exercise real spawned arm channels and durable phase gates with synthetic clients."""

import json
import multiprocessing
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sim" / "so101"))
import evaluate as ev
from worker import exchange


class CoordinatorTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "test"
        self.cases = ev.load_manifest()
        self.sessions = {w: dict(id=f"test-{w}", model=ev.ASTRA, exposed=False,
                                 verified_by="test fixture", settings="synthetic") for w in "ABC"}
        frozen = patch("evaluate.fingerprint", return_value={"revision": "test", "manifest_sha256": "test"})
        frozen.start()
        self.addCleanup(frozen.stop)
        self.run = ev.initialize(self.root, self.cases, self.sessions)

    def test_distinct_model_sessions_and_blocker(self):
        for field, value in [("model", "other"), ("verified_by", ""), ("id", "test-B")]:
            changed = {**self.sessions, "A": {**self.sessions["A"], field: value}}
            with self.assertRaises(ValueError):
                ev.validate_sessions(changed)
        blocked = self.root.parent / "unavailable"
        ev.initialize(blocked, self.cases, {}, "launcher unavailable")
        results = [json.loads(line) for line in (blocked / "results.jsonl").read_text().splitlines()]
        self.assertEqual(len(results), 50)
        self.assertTrue(all(r["status"] == "blocked" for r in results))

    def test_crash_keeps_partial_records_and_failures_and_seals_round(self):
        with self.assertRaises(ValueError):
            ev.phase_run(self.root, self.run, self.cases, "E")
        with self.assertRaises(ValueError):
            ev.publish(self.root, self.run, "P2", "review")
        for index, c in enumerate(self.run["assignments"][:15]):
            row = dict(c, status="fail" if index else "started", reason="goal missed")
            ev.save(ev.outcome(self.root, c), ev.encode(row))
        results = ev.summarize(self.root, self.run)
        self.assertEqual(results[0]["status"], "infrastructure_error")
        self.assertEqual(results[1]["status"], "fail")
        self.assertEqual(results[15]["status"], "blocked")
        self.assertEqual(len({r["id"] for r in results}), 50)
        self.assertEqual(results, ev.summarize(self.root, self.run))
        ev.publish(self.root, self.run, "P2", "review")
        with self.assertRaises(ValueError):
            ev.publish(self.root, self.run, "P2", "different")
        with self.assertRaises(ValueError):
            ev.phase_run(self.root, self.run, self.cases, "P1")
        for c in self.run["assignments"][15:30]:
            ev.save(ev.outcome(self.root, c), ev.encode(dict(c, status="fail", reason="goal missed")))
        ev.publish(self.root, self.run, "E", "frozen")
        ev.check_run(self.root, self.run, self.cases)
        ev.book(self.root, "E").write_text("new instructions")
        with self.assertRaisesRegex(ValueError, "Frozen playbook"):
            ev.check_run(self.root, self.run, self.cases)

    def test_real_processes_separate_state_channels_and_hide_verdicts(self):
        channels = []
        children = []
        try:
            for worker, session in self.sessions.items():
                case = next(c for c in self.cases if c["worker"] == worker)
                channel = self.root / worker / "requests"
                channel.mkdir()
                channels.append(channel)
                proc = multiprocessing.get_context("spawn").Process(
                    target=ev.run_worker, args=(self.root, channel, [case], session, ""))
                proc.start()
                children.append(proc)
            for channel in channels:
                packet = exchange(channel, '{"op":"next"}')
                self.assertTrue(packet["initial"]["simulation"])
                self.assertNotIn("id", packet)
                self.assertNotIn("phase", packet)
            motion = '{"op":"move","deg":{"shoulder_pan":18},"predict":"turn left"}'
            self.assertGreater(exchange(channels[0], motion)["time_s"], 0)
            for channel in channels[1:]:
                self.assertEqual(exchange(channel, '{"op":"observe"}')["time_s"], 0)
            finish = '{"op":"finish","report":"measured","lesson":"inspect feedback"}'
            for channel, message in zip(channels, [finish, '{"op":"observe","op":"reset"}', finish]):
                self.assertEqual(exchange(channel, message), {"closed": True, "phase_complete": True})
            for proc in children:
                proc.join(timeout=10)
                self.assertEqual(proc.exitcode, 0)
            rows = ev.summarize(self.root, self.run)
            scored = [r for r in rows if r["status"] != "blocked"]
            self.assertEqual([r["status"] for r in scored], ["pass", "fail", "fail"])
            self.assertEqual(len({r["pid"] for r in scored}), 3)
            self.assertEqual(len({r["session"] for r in scored}), 3)
            self.assertEqual(len((self.root / "A/lessons.jsonl").read_text().splitlines()), 1)
        finally:
            for proc in children:
                if proc.is_alive():
                    proc.terminate()
                proc.join()
