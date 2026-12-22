"""Check the powered rehearsal through both scripted and real input paths."""

from dataclasses import replace
import json
from pathlib import Path
import subprocess
import time
import unittest

from sim.so101.safety.bench import Bench
from sim.so101.safety.rehearsal import OBSERVE, STOP, FAULTS, rehearse, step_request, reversal
from sim.so101.safety.scoring import Score


class RehearsalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = rehearse()

    def test_fresh_approvals_and_replay(self):
        self.assertEqual(len(self.report["startup"]), 5)
        for row in self.report["startup"]:
            self.assertTrue(row["refused"])
            self.assertEqual(row["unauthorized"], 0)
        self.assertTrue(self.report["replay"]["passed"])
        self.assertEqual(self.report["replay"]["unauthorized"], 0)
        json.dumps(self.report, allow_nan=False)

    def test_nominal_and_hidden_errors_are_scored_independently(self):
        rows = self.report["reversals"]
        self.assertEqual(len({(r["condition"], r["joint"], r["sign"]) for r in rows}), 30)
        for r in rows:
            self.assertTrue(r["measured"], r)
            self.assertEqual(r["plant_passed"], r["condition"] in ("baseline", "timing"))
            out, back = r["legs"]
            self.assertGreater(back["request"]["seq"], out["request"]["seq"])
            self.assertLess(back["request"]["delta_deg"] * out["request"]["delta_deg"], 0)
            for leg in (out, back):
                self.assertLessEqual(leg["measured_error_deg"], .25)
                self.assertLessEqual(leg["estimated_peak_deg_s"], 1.)
                self.assertFalse(leg["plant"]["contacts"])
                self.assertFalse(leg["plant"]["warning"])
                self.assertFalse(leg["plant"]["range_error"])
                self.assertLessEqual(leg["plant"]["unintended_deg"], .25)
                if r["condition"] == "combined":
                    self.assertGreater(leg["plant"]["link_error_deg"], .7)
        again = Bench("combined-wrist_roll-1", "combined")
        self.assertTrue(again.start(True))
        self.assertIn(reversal(again, "wrist_roll", 1), rows)

    def test_watchdog_and_stop_criteria_include_motion_after_power_loss(self):
        cases = {r["fault"]: r for r in self.report["interruptions"]}
        self.assertEqual(set(cases), set(FAULTS))
        self.assertEqual(set(self.report["hazards_ms"]), {"power", "hold_loss"})
        for name, hazards in self.report["hazards_ms"].items():
            self.assertEqual(hazards, {"contact_ms": 700 + cases[name]["plant"]["contact_ms"]})
        for name, row in cases.items():
            self.assertTrue(row["controller_passed"], row)
            self.assertFalse(row["resumed"])
            self.assertEqual(row["unauthorized"], 0)
            self.assertLessEqual(row["latency_ms"], row["deadline_ms"])
            self.assertEqual(row["plant"]["duration_ms"], 1500)
            self.assertFalse(row["plant"]["warning"])
            if name in ("power", "hold_loss"):
                self.assertFalse(row["plant"]["passed"])
                self.assertEqual(row["power_latency_ms"], 10)
                self.assertGreater(row["plant"]["excursion_deg"], 5)
                self.assertGreater(row["plant"]["drop_mm"], 200)
                self.assertIn("bench", row["plant"]["contacts"][0])
            if name not in ("stop", "silence"):
                self.assertEqual(row["hold"], "unknown")
        self.assertEqual(cases["hold_loss"]["held_before_cut"], "measured")
        self.assertGreater(cases["hold_loss"]["plant"]["contact_ms"],
                           cases["power"]["plant"]["contact_ms"])
        self.assertEqual(cases["silence"]["latency_ms"], 250)
        self.assertEqual(cases["missing"]["latency_ms"], 28)
        self.assertEqual(cases["stop"]["latency_ms"], 0)
        self.assertTrue(cases["stop"]["plant"]["passed"])
        self.assertEqual(cases["stop"]["hold"], "measured")

    def test_transport_exposes_only_motor_packets_and_estimates(self):
        b = Bench("private", "combined")
        self.assertTrue(b.start(True))
        times = []
        for _ in range(30):
            for _ in range(5):
                b.tick()
            o = b.command(OBSERVE)
            self.assertEqual(set(o), {"ok", "state", "session", "time_ms", "reason", "feedback_error",
                                      "hold", "result", "active", "frame", "angles_deg", "speeds_deg_s"})
            f = o["frame"]
            self.assertEqual(set(f), {"seq", "acquired_ms", "received_ms", "counts", "goals_deg",
                                      "session", "arm_id", "profile", "powered", "faults"})
            self.assertTrue(all(type(x) is int for x in f["counts"]))
            self.assertEqual(len(f["counts"]), 6)
            times.append(f["received_ms"] - f["acquired_ms"])
            self.assertGreater(abs(o["angles_deg"][1]-b.truth["links_deg"][1]), .5)
        self.assertTrue(2 <= min(times) < max(times) <= 6)

    def test_transient_contact_and_range_failure_are_retained(self):
        b = Bench("early")
        score = Score(0, b.truth)
        score.add(2, {**b.truth, "contacts": [["bench", "link"]], "in_range": False})
        score.add(4, {**b.truth, "warning": True})
        for now in range(6, 1502, 2):
            score.add(now, b.truth)
        self.assertEqual(score.stop()["contact_ms"], 2)
        self.assertTrue(score.stop()["warning"])
        self.assertTrue(score.stop()["range_error"])
        self.assertFalse(score.stop()["passed"])

    def test_deadline_with_small_unresolved_miss_and_fresh_client(self):
        b = Bench("timeout")
        self.assertTrue(b.start(True))
        obs = b.command(OBSERVE)
        b.command(step_request(obs, "slow", delta=.4))
        for i in range(1000):
            b.tick(lambda f: replace(f, counts=obs["frame"]["counts"]))
            if i % 50 == 0:
                b.command(OBSERVE)
        self.assertEqual(b.policy.reason, "deadline")
        self.assertEqual(b.policy.result["outcome"], "cancelled")

    def test_real_stalled_input_cannot_pause_watchdog(self):
        script = Path(__file__).resolve().parents[2] / "sim/so101/run-safety"
        with subprocess.Popen([script, "session", "--authorize-sim"], text=True,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            def send(line):
                print(line, file=proc.stdin, flush=True)
                return json.loads(proc.stdout.readline())

            try:
                self.assertFalse(send('{"op":"observe","op":"stop"}')["ok"])
                self.assertFalse(send('{"op":"observe","v":NaN}')["ok"])
                o = send(json.dumps(OBSERVE))
                self.assertEqual(o["state"], "ready")
                self.assertTrue(send(json.dumps(step_request(o, "stall")))["ok"])
                proc.stdin.write('{"op":"obs')
                proc.stdin.flush()
                time.sleep(.5)
                end = send('erve"}')
                self.assertGreaterEqual(end["time_ms"]-o["time_ms"], 250)
                self.assertEqual(end["reason"], "client_timeout")
                self.assertEqual(end["result"]["outcome"], "cancelled")
                self.assertEqual(send(json.dumps(STOP))["state"], "latched")
                self.assertFalse(send(json.dumps(step_request(end, "again")))["ok"])
                proc.stdin.close()
                self.assertEqual(proc.wait(timeout=5), 0)
            finally:
                if proc.poll() is None:
                    proc.terminate()

    def test_transient_startup_fault_needs_a_new_operator_decision(self):
        b = Bench("boot")
        self.assertFalse(b.start(True, lambda f: replace(f, arm_id="wrong") if f.seq == 1 else f))
        self.assertEqual(b.policy.state, "latched")
        self.assertEqual(b.policy.reason, "identity")
        self.assertIsNone(b.output)
        self.assertEqual(b.policy.runs, 0)
        self.assertTrue(b.policy.authorize())
        self.assertEqual(b.policy.state, "ready")
        self.assertIsNone(b.policy.move)

    def test_idle_drift_blocks_requests_even_below_tracking_cutoff(self):
        b = Bench("drift")
        self.assertTrue(b.start(True))
        for _ in range(20):
            b.tick(lambda f: replace(f, counts=(f.counts[0]+(f.seq-50)//2, *f.counts[1:])))
        obs = b.command(OBSERVE)
        self.assertEqual(obs["state"], "latched")
        self.assertEqual(obs["reason"], "idle_motion")
        self.assertFalse(b.command(step_request(obs, "during-drift"))["ok"])
        for _ in range(20):
            b.tick(lambda f: replace(f, counts=(f.counts[0]+(f.seq-50)//2, *f.counts[1:])))
        self.assertIsNone(b.command(OBSERVE)["frame"])
        self.assertEqual(b.policy.state, "latched")
        self.assertEqual(b.policy.accepted, 0)
