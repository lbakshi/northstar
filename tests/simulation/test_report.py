"""Report metrics must stay honest about missing sessions and measurements."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sim" / "so101"))
from challenges import load_manifest
from report import render


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.run = {"id": "local-1", "revision": "abc123", "manifest_sha256": "f" * 64,
                    "sessions": {}, "books": {}}
        self.rows = []
        for case in load_manifest():
            worker = case["worker"]
            minute = "0" if worker == "A" else "1" if worker == "B" else "2"
            self.rows.append({
                "id": case["id"], "phase": case["phase"], "worker": worker,
                "status": "pass", "reason": "verified", "error": None if case["id"].startswith("R") else 1,
                "motions": 0 if case["id"].startswith("R") else 2,
                "requests": 3, "unexpected_contact": False, "trace_complete": True,
                "started": f"2026-12-22T12:0{minute}:00.000000Z",
                "ended": f"2026-12-22T12:0{minute}:30.000000Z",
                "first_request": f"2026-12-22T12:0{minute}:01.000000Z",
                "last_request": f"2026-12-22T12:04:00.000000Z",
            })

    def test_phase_counts_metrics_and_actual_overlap(self):
        report = render(self.run, self.rows)
        self.assertIn("| P1 | 15/15 | 12/12 | 3/3 | 0 | 0 | 0 | 12 | 0 | 0 | 15/15 | 119.000 s |", report)
        self.assertIn("| P2 | 15/15 | 12/12 | 3/3", report)
        self.assertIn("| E | 20/20 | 16/16 | 4/4", report)
        self.assertIn("| E | XYZ | 4 | 1.000 mm | 1.000 mm |", report)
        self.assertIn("| E | Joint | 4 | 1.000 ° | 1.000 ° |", report)
        self.assertIn("Reserved target · not met or unverified", report)
        self.assertIn("session unverified", report)

    def test_exceptions_and_missing_measurements_are_explicit(self):
        self.rows[0].update(status="fail", reason="timeout", error=12, motions=3,
                            unexpected_contact=True, trace_complete=False)
        self.rows[1] = {k: self.rows[1][k] for k in ("id", "phase", "worker")}
        self.rows[1].update(status="blocked", reason="model unavailable")
        self.rows[2].update(status="infrastructure_error", reason="fixture mismatch",
                            error=None, first_request=None, last_request=None)
        report = render(self.run, self.rows)
        self.assertIn("1 | 1 | 1 |", report)
        self.assertIn("| P1 | 15/15 | 9/12 | 3/3 | 1 | 1 | 1 |", report)
        self.assertIn("| 12 | 1 | 1 | 13/15 |", report)
        self.assertIn("J01 (timeout)", report)
        self.assertIn("P03 (model unavailable)", report)
        self.assertIn("X02 (fixture mismatch)", report)
        self.assertIn("unverified", report)
        self.assertIn("12.000 °", report)

    def test_reserved_target_requires_model_and_unexposed_sessions(self):
        self.run["sessions"] = {w: {"id": f"session-{w}", "model": "gpt-6.3-astra",
                                     "exposed": False} for w in "ABC"}
        self.assertIn("Reserved target · met", render(self.run, self.rows))
        self.run["sessions"]["C"]["exposed"] = True
        self.assertIn("Reserved target · not met or unverified", render(self.run, self.rows))

    def test_sequential_cases_do_not_claim_worker_overlap(self):
        self.run["sessions"] = {w: {"id": f"session-{w}", "model": "gpt-6.3-astra",
                                     "exposed": False} for w in "ABC"}
        for row in self.rows:
            minute = {"A": "00", "B": "01", "C": "02"}[row["worker"]]
            row["first_request"] = f"2026-12-22T12:{minute}:00.000000Z"
            row["last_request"] = f"2026-12-22T12:{minute}:30.000000Z"
        report = render(self.run, self.rows)
        self.assertIn("| E | 20/20 | 16/16 | 4/4 | 0 | 0 | 0 | 16 | 0 | 0 | 20/20 | 0.000 s |", report)
        self.assertIn("Reserved target · not met or unverified", report)

    def test_duplicate_result_is_rejected(self):
        self.rows[-1] = self.rows[0].copy()
        with self.assertRaises(ValueError):
            render(self.run, self.rows)
