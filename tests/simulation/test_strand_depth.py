"""Synthetic wrist pairs and private temporary maps only. No pilot or model service."""

from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from adapters.skydive import strand_depth as sd
from adapters.skydive.astra_guard import Guard
from adapters.skydive.astra_session import run_goal
from adapters.skydive.environment_library import EnvironmentLibrary
from adapters.skydive.task_scene import bench_store
from adapters.skydive.wrist_geometry import WristGeometry
from tests.simulation.test_astra_director import decision
from tests.simulation.test_astra_peer import sample
from tests.simulation.test_framing_session import GOAL, PairedArm, STAMP


def exposure(g, point, count, stamp, *, blank=False, offset=(0, 0)):
    pose = [2000 + count] + [2000] * 5
    s = sample(stamp, measured=pose, goals=pose)
    xy = sd._native(g.view(s), point)
    x, y = np.rint(xy + offset).astype(int)
    pixels = np.full((600, 800), 100, np.uint8)
    if not blank:
        pixels[y-10:y+11, x-10:x+11] = np.random.default_rng(77).integers(
            0, 255, size=(21, 21), dtype=np.uint8)
    buf = BytesIO()
    Image.fromarray(pixels).save(buf, format="JPEG", quality=98)
    s["jpeg"] = buf.getvalue()
    tip = np.rint((np.array([x, y]) + .5) * 1000 / sd.SIZE).astype(int).tolist()
    report = dict(capture_ms=stamp, tip=tip, hazard="uncertain", gap=0,
                  box=[], target="partial", cropped=["left"], outline=[])
    return s, g.view(s), report


class StrandDepthTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.store = bench_store(self.root)
        self.g = WristGeometry()
        origin = self.g.view(sample(STAMP))
        self.point = origin.eye + origin.axes[:, 2] * 300
        self.rows = [[*(origin.eye + origin.axes @ [i*18, 60, 300]).tolist(),
                      100, 100, 100, STAMP] for i in range(-4, 5)]
        self.store.save(self.rows)

    def step(self, depth, count, tick, *, rows=None, change=None, **kwargs):
        s, view, report = exposure(self.g, self.point, count, STAMP + tick, **kwargs)
        rows = self.rows if rows is None else rows
        if change:
            change(s, report)
        hint = depth.prepare(s, view, rows)
        # A planner can mutate the shared pose between capture and inspection.
        self.g.eye([2048]*6)
        result = depth.measure(report, self.g, view, rows)
        self.assertFalse(result["motion_permitted"])
        self.assertEqual(result["clearance"], "unknown")
        return hint, result

    def seed(self):
        depth = sd.StrandDepth(self.store)
        for tick, count in enumerate((-36, -18, 0)):
            _, r = self.step(depth, count, tick)
        self.assertEqual(r["status"], "multi_view")
        return r

    def test_three_measured_views_restore_pose_and_fit_known_point(self):
        r = self.seed()
        self.assertEqual(r["views"], 3)
        self.assertAlmostEqual(r["camera_range_mm"], 300, delta=12)
        np.testing.assert_allclose(self.g.data.camera("wrist").xpos*1000,
                                   self.g.view(sample(STAMP)).eye)
        self.assertEqual(r["map_support"], "no_nearby_point")
        self.assertGreater(r["pixel_sensitivity_mm"], 0)
        self.assertLessEqual(r["residual_px"], 2.5)
        self.assertAlmostEqual(r["gripper_box_distance_mm"],
                               sd._gripper_distance(self.g, self.point), delta=12)
        self.assertNotIn("signature", json.dumps(r))
        self.assertEqual(EnvironmentLibrary(self.root, self.store.identity).export(), {})

    def test_fresh_visual_match_is_still_history_not_a_new_triangulation(self):
        first = self.seed()
        hint, old = self.step(sd.StrandDepth(bench_store(self.root)), 0, 500)
        self.assertTrue(hint)
        self.assertEqual(old["status"], "historical_projection")
        self.assertEqual(old["source_ms"], first["capture_ms"])
        self.assertLess(old["source_ms"], old["capture_ms"])
        self.assertEqual(self.store.load_tip()["capture_ms"], first["capture_ms"])
        self.store.clear()
        self.assertEqual(self.step(sd.StrandDepth(self.store), 0, 600)[1]["status"], "unknown")

    def test_wrong_map_same_stamp_occlusion_missing_tip_contact_and_expiration(self):
        self.seed()
        other = [[r[0]+1, *r[1:]] for r in self.rows]
        for kw in ({"rows": other}, {"rows": self.rows[:7]}, {"blank": True},
                   {"change": lambda s, e: e.update(tip=[])},
                   {"change": lambda s, e: e.update(hazard="contact")},
                   {"change": lambda s, e: s.update(simulation=True)}):
            self.assertEqual(self.step(sd.StrandDepth(self.store), 0, 10, **kw)[1]["status"],
                             "unknown")
        self.assertEqual(self.step(sd.StrandDepth(self.store), 0, 86_500_000)[1]["status"], "unknown")

    def test_duplicate_views_weak_baseline_skew_fault_and_mismatched_capture(self):
        for failure in (lambda s, e: s.update(ms=s["capture"]+26),
                        lambda s, e: s.update(faults=[True]*6),
                        lambda s, e: e.update(capture_ms=s["capture"]-1),
                        lambda s, e: s.update(state="Moving"),
                        lambda s, e: s.update(capture=s["capture"]+1)):
            tracker = sd.StrandDepth()
            for i, count in enumerate((-36, -18, 0)):
                _, r = self.step(tracker, count, i, change=failure if i == 2 else None)
            self.assertEqual(r["status"], "unknown")
        for counts in ((0, 0, 0), (-36, -36, 0), (-36, -35, 0), (-10, -5, 0)):
            tracker = sd.StrandDepth()
            for i, count in enumerate(counts):
                self.assertEqual(self.step(tracker, count, i)[1]["status"], "unknown")

    def test_old_repeated_future_or_unpaired_exposures_cannot_create_a_range(self):
        for tick in (0, 1, 300_001):
            d = sd.StrandDepth()
            self.step(d, -36, 0)
            self.step(d, -18, 1)
            self.assertEqual(self.step(d, 0, tick)[1]["status"], "unknown")
        self.seed()
        for change in (lambda s, e: s.pop("ms"),
                       lambda s, e: s.update(id="different"),
                       lambda s, e: s["row"][0].__setitem__(0, 2012)):
            self.assertEqual(self.step(sd.StrandDepth(self.store), 0, 100,
                                       change=change)[1]["status"], "unknown")
        future = self.rows + [[0, 0, 0, 0, 0, 0, STAMP+101]]
        self.assertEqual(self.step(sd.StrandDepth(self.store), 0, 100, rows=future)[1]["status"],
                         "unknown")

    def test_substantial_translation_with_weak_parallax_is_insufficient(self):
        v = self.g.view(sample(STAMP))
        observations = []
        for i in range(3):
            view = sd._Sight(self.g.view(sample(STAMP+i)), np.array([400, 300]))
            view.view.eye = v.eye + v.axes[:, 2]*i*10
            observations.append(view)
        self.assertIsNone(sd._solve(observations))

    def test_changed_endpoint_disagrees_with_reacquired_tip(self):
        self.seed()
        d = sd.StrandDepth(self.store)
        hint, result = self.step(d, 0, 200, change=lambda s, e: e.update(tip=[150, 100]))
        self.assertTrue(hint)
        self.assertEqual(result["status"], "conflict")
        self.assertNotIn("camera_range_mm", result)
        self.assertEqual(self.step(d, 0, 500)[1]["status"], "unknown")

    def test_ambiguous_feature_and_unsupported_motion_do_not_fit(self):
        gray = np.full((600, 800), 100, np.uint8)
        gray[290:311, :] = np.tile(np.arange(8)*30, 100)
        self.assertIsNone(sd._correlate(gray, [400, 300], gray[290:311,390:411].astype(float)))
        d = sd.StrandDepth()
        self.step(d, -36, 0)
        self.step(d, -18, 1, offset=(11, 0))
        self.assertEqual(self.step(d, 0, 2)[1]["status"], "unknown")

    def test_nearby_map_layer_may_support_or_veto_but_never_supply_tip_range(self):
        v = self.g.view(sample(STAMP))
        for delta, status in ((0, "multi_view"), (150, "conflict")):
            obstacle = [*(self.point + v.axes[:, 2]*delta).tolist(), 100, 100, 100, STAMP]
            d = sd.StrandDepth()
            self.step(d, -36, 0)
            self.step(d, -18, 1)
            _, r = self.step(d, 0, 2, rows=[obstacle])
            self.assertEqual(r["status"], status)
            if delta:
                self.assertNotIn("camera_range_mm", r)
            else:
                self.assertEqual(r["map_support"], "consistent_projection")

    def test_stationary_reinspection_gets_history_without_authorizing_a_move(self):
        self.seed()
        arm = PairedArm()
        observations = []
        def observe():
            arm.stamp += 120
            return exposure(self.g, self.point, 0, arm.stamp)[0]
        arm.observe = observe
        def inspect(goal, s, cancelled):
            observations.append(s)
            return exposure(self.g, self.point, 0, s["capture"])[2]
        with Guard() as guard:
            result = run_goal(arm, GOAL, 6, guard, physical=True, attended_framing=True,
                              watch_strand=True, inspector=inspect, memory=self.root/"goals.json",
                              model=lambda *_: self.fail("Ambiguous gap reached motion planning"),
                              mapper=lambda _: dict(status="first_view", tracked_features=0),
                              announce=lambda _: None)
        first, second = observations
        self.assertTrue(first["tip_hint"])
        self.assertIsNone(first["tip_depth"])
        self.assertTrue(second["shadow_check"])
        self.assertEqual(second["tip_depth"]["status"], "historical_projection")
        self.assertEqual((result.outcome, arm.moves), ("stopped", []))

    def test_advisory_report_reaches_planner_and_cancellation_preempts_measurement(self):
        self.seed()
        arm = PairedArm()
        def observe():
            arm.stamp += 120
            return exposure(self.g, self.point, 0, arm.stamp)[0]
        arm.observe = observe
        def model(prompt, jpeg, cancelled):
            info = json.loads(prompt.splitlines()[-1])
            summary = info["observation"]["relative_spatial_summary"]["framing"]
            self.assertEqual(summary["tip_depth"]["status"], "historical_projection")
            self.assertNotIn("signature", prompt)
            return decision(prompt, "stop", [0]*6)
        for cancel in (False, True):
            with Guard() as guard:
                def inspect(goal, s, cancelled):
                    if cancel:
                        guard.closed.set()
                    return dict(exposure(self.g, self.point, 0, s["capture"])[2], hazard="none")
                def check():
                    return run_goal(arm, GOAL, 2, guard, physical=True, inspector=inspect,
                                    memory=self.root/"goals.json", model=model,
                                    mapper=lambda _: dict(status="first_view", tracked_features=0),
                                    announce=lambda _: None)
                if cancel:
                    with patch.object(sd.StrandDepth, "measure") as measure, self.assertRaises(InterruptedError):
                        check()
                    measure.assert_not_called()
                else:
                    self.assertEqual(check().outcome, "stopped")
        self.assertFalse(arm.moves)


class RegisteredHistory(unittest.TestCase):
    """Reproject with independent image support, never change fresh rays."""

    def setUp(self):
        self.store = bench_store(Path(self.enterContext(TemporaryDirectory())))
        self.g = WristGeometry()
        v = self.g.view(sample(STAMP))
        self.point = v.eye + v.axes[:, 2] * 300
        self.rows = [[*(v.eye + v.axes @ [x, y, 300]).tolist(), 110, 110, 110, STAMP]
                     for x in (-80, -32, 32, 80) for y in (-65, 65)]
        self.store.save(self.rows)
        s, view, report = self.make(0)
        d = sd.StrandDepth(self.store)
        d.prepare(s, view, self.rows)
        d._remember(dict(xyz_mm=self.point.tolist(), capture_ms=STAMP, views=5,
                         sensitivity_mm=30, max_error_px=.5), view, np.array([400, 300]), self.rows)

    def make(self, tick, *, tip=(0, 0), shifts=None):
        s = sample(STAMP+tick)
        view = self.g.view(s)
        pixels = np.full((600, 800), 110, np.uint8)
        rng = np.random.default_rng(3)
        for r, delta in zip([*self.rows, self.point], [*(shifts or [(0, 0)]*8), tip], strict=True):
            x, y = np.rint(sd._native(view, r[:3])).astype(int) + delta
            pixels[y-10:y+11, x-10:x+11] = rng.integers(0, 220, (21, 21), dtype=np.uint8)
        buf = BytesIO()
        Image.fromarray(pixels).save(buf, format="JPEG", quality=98)
        s["jpeg"] = buf.getvalue()
        xy = np.rint((np.array([x, y])+.5)*1000/sd.SIZE).astype(int).tolist()
        return s, self.g.view(s), dict(capture_ms=s["capture"], tip=xy, hazard="uncertain")

    def observe(self, d, tick, **kw):
        s, view, report = self.make(tick, **kw)
        hint = d.prepare(s, view, self.rows)
        return hint, d.measure(report, self.g, view, self.rows)

    def test_shift_supported_by_surrounding_landmarks_remains_historical(self):
        prior = self.store.load_tip()
        d = sd.StrandDepth(self.store)
        for i in (10, 20):
            hint, report = self.observe(d, i, tip=(-8,-3), shifts=[(-7,-3)]*8)
            self.assertTrue(hint)
            self.assertEqual(report["status"], "historical_projection")
            self.assertGreaterEqual(report["registration_anchors"], 6)
            self.assertGreater(report["unadjusted_error_px"], 7)
            self.assertLess(report["registered_error_px"], 2.5)
            self.assertEqual(report["clearance"], "unknown")
            self.assertFalse(report["motion_permitted"])
            self.assertNotIn("features", report)
        self.assertEqual(len(d.sights), 1)
        self.assertEqual(self.store.load_tip(), prior)

    def test_tip_motion_split_support_and_old_record_do_not_earn_correction(self):
        for shifts in ([(0,0)]*8, [(-6,-3)]*4+[(5,2)]*4, [(4,5)]*8):
            hint, report = self.observe(sd.StrandDepth(self.store), 10, tip=(-7,-3), shifts=shifts)
            self.assertIsNone(hint)
            self.assertNotIn("camera_range_mm", report)
        prior = self.store.load_tip()
        prior.pop("features")
        self.store.save_tip(prior)
        self.assertIsNone(self.observe(sd.StrandDepth(self.store), 10,
                                      tip=(-7,-3), shifts=[(-6,-3)]*8)[0])

    def test_all_landmarks_on_one_side_cannot_register(self):
        prior = self.store.load_tip()
        with patch.object(sd, "_match", side_effect=lambda gray, p, signature: p+[-6,-3]):
            self.assertIsNone(sd._registration(None, self.g.view(sample(STAMP+1)), self.rows,
                                               set(prior["anchors"]), prior, np.array([100,300])))
