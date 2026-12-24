"""Check paired reversals, including the assumptions that make them worse."""

import json
import unittest

from sim.so101.safety.accuracy import accuracy, adjusted_pair, alignment_goals
from sim.so101.safety.bench import Bench, SEED
from sim.so101.safety.controller import STEP, TOL
from sim.so101.safety.rehearsal import OBSERVE
from sim.so101.twin.profile import bench_model


class AccuracyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = accuracy()

    def test_original_breakdown_and_opposite_start_replication(self):
        json.dumps(self.report, allow_nan=False)
        self.assertEqual([run["seed"] for run in self.report["runs"]], [SEED, SEED + 1])
        for side, run in zip((1, -1), self.report["runs"], strict=True):
            rows = run["cases"]
            self.assertEqual(len(rows), 30)
            keys = set()
            elbow_misses = shoulder_misses = 0
            for row in rows:
                pair = row["control"]
                keys.add((pair["condition"], pair["joint"], pair["sign"]))
                self.assertEqual(row["flank"], side * pair["sign"])
                self.assertEqual(row["startup_frames"], 50)
                self.assertTrue(pair["measured"])
                self.assertFalse(row["hazards_ms"])
                self.assertEqual(pair["plant_passed"], pair["condition"] in ("baseline", "timing"))
                missed = set(row["held_misses"])
                if row["moving_miss"]:
                    missed.add(pair["joint"])
                self.assertEqual(missed, {name for leg in pair["legs"] for name, error in
                                          leg["plant"]["joint_error_deg"].items() if error > TOL})
                elbow_misses += "elbow_flex" in missed
                shoulder_misses += "shoulder_lift" in missed
            self.assertEqual(len(keys), 30)
            self.assertEqual((elbow_misses, shoulder_misses), (18, 13))
            totals = [sum(s[k] for s in run["summary"].values())
                      for k in ("original_passed", "moving_only", "held_only", "both")]
            self.assertEqual(totals, [12, 2, 7, 9])

    def test_crossed_assumptions_keep_the_same_link_goals_and_motor_limits(self):
        for run in self.report["runs"]:
            for row in run["cases"]:
                control = row["control"]
                self.assertEqual([t["half_play_deg"] for t in row["trials"]], [0., .5])
                for trial in row["trials"]:
                    pair = trial["pair"]
                    play = control["condition"] in ("backlash", "combined")
                    matched = play == (trial["half_play_deg"] == .5)
                    self.assertEqual(trial["passed"], matched)
                    self.assertEqual(trial["setup_passed"], matched)
                    self.assertEqual(pair["plant_passed"], matched)
                    self.assertTrue(pair["measured"])
                    self.assertFalse(trial["hazards_ms"])
                    self.assertEqual([s["request"]["joint"] for s in trial["setup"]],
                                     ["shoulder_lift", "elbow_flex"])
                    for step in trial["setup"] + pair["legs"]:
                        self.assertTrue(step["measured"])
                        self.assertLessEqual(abs(step["request"]["delta_deg"]), STEP)
                        self.assertLessEqual(step["plant"]["unintended_deg"], TOL)
                    for original, adjusted in zip(control["legs"], pair["legs"], strict=True):
                        self.assertEqual(adjusted["link_target_deg"], original["target_deg"])
                        self.assertNotEqual(adjusted["target_deg"], original["target_deg"])
                        self.assertEqual(adjusted["request"]["joint"], control["joint"])
                        self.assertGreater(adjusted["request"]["delta_deg"] *
                                           original["request"]["delta_deg"], 0)
                        if matched:
                            self.assertLess(adjusted["plant"]["link_error_deg"], .16)

    def test_indistinguishable_counts_and_different_links_get_identical_setup_commands(self):
        for run in self.report["runs"]:
            cases = {x["control"]["condition"]: x for x in run["cases"]
                     if x["control"]["joint"] == "wrist_roll" and x["flank"] == 1}
            rigid, play = cases["baseline"], cases["backlash"]
            self.assertEqual(rigid["history_id"], play["history_id"])
            self.assertGreater(play["startup_links_deg"][2] - rigid["startup_links_deg"][2],
                               2 * TOL)
            for a, b in zip(rigid["trials"], play["trials"], strict=True):
                self.assertEqual([s["target_deg"] for s in a["setup"]],
                                 [s["target_deg"] for s in b["setup"]])
                self.assertNotEqual(a["passed"], b["passed"])


class AlignmentGuardTest(unittest.TestCase):
    def test_scoring_reference_cannot_steer_or_short_circuit_a_reversal(self):
        reference = bench_model()
        outputs = []
        for offset in (0., 5.):
            b = Bench("reference")
            self.assertTrue(b.start(True))
            start = b.command(OBSERVE)["angles_deg"]
            back = (offset, *start[1:])
            out = (*back[:4], back[4] + STEP, back[5])
            result = adjusted_pair(b, reference, 0., "wrist_roll", 1, (out, back))
            self.assertEqual(result["passed"], offset == 0.)
            self.assertTrue(result["pair"]["measured"])
            outputs.append([(l["request"], l["target_deg"], l["end_ms"])
                            for l in result["setup"] + result["pair"]["legs"]])
        self.assertEqual(outputs[0], outputs[1])

    def test_missing_assumptions_and_invalid_counts_cannot_produce_goals(self):
        reference = bench_model()
        for play in (None, True, -.5, float("nan")):
            with self.assertRaises(ValueError):
                alignment_goals(reference, [2047] * 6, play)
        with self.assertRaises(ValueError):
            alignment_goals(reference, [2047] * 5, .5)
        reference.opt.gravity[:] = 0
        with self.assertRaises(ValueError):
            alignment_goals(reference, [2047] * 6, .5)

    def test_no_setup_while_locked_or_follow_up_after_drive_fault(self):
        reference = bench_model()
        for granted in (False, True):
            b = Bench("guard")
            self.assertEqual(b.start(granted), granted)
            start = b.command(OBSERVE)["angles_deg"]
            b.drive_faults = (True,) * 6
            result = adjusted_pair(b, reference, .5, "wrist_roll", 1, (start, start))
            self.assertFalse(result["passed"])
            self.assertIsNone(result["pair"])
            self.assertEqual(len(result["setup"]), int(granted))
            self.assertEqual(b.policy.accepted, int(granted))
            if granted:
                self.assertEqual(result["setup"][0]["reason"], "drive")
                self.assertEqual(b.policy.state, "latched")
