"""Known synthetic silhouettes. No network, camera, pilot or stored scans."""

from io import BytesIO
import json
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from adapters.skydive.framing_coverage import FramingHistory
from adapters.skydive.framing_evidence import validate_evidence
from adapters.skydive.framing_session import CameraPlan
from tests.simulation.test_astra_peer import sample
from tests.simulation.test_framing import assess


def tree(dx, dy, tick, *, pose=None):
    """Translate one textured canopy and trunk. Keep its hidden pixels for scoring only."""
    y, x = np.mgrid[0:108, 0:121]
    shape = ((y < 97) & (abs(x-60) <= y*60/96)) | ((y >= 97) & (abs(x-60) <= 6))
    visible = shape & (x+dx >= 0) & (y+dy >= 0) & (x+dx < 160) & (y+dy < 120)
    texture = np.random.default_rng(391).integers(35, 230, size=shape.shape, dtype=np.uint8)
    canvas = Image.new("L", (160, 120), 26)
    canvas.paste(Image.fromarray(texture), (dx, dy), Image.fromarray(shape))
    buf = BytesIO()
    canvas.resize((320, 240), Image.Resampling.NEAREST).save(buf, "JPEG", quality=96)
    s = sample(tick, measured=[2000 + (tick if pose is None else pose)] + [2000]*5,
               jpeg=buf.getvalue())
    # Clip the outline to the left and top sensor edges.
    top = max(0, -dy)
    vertices = [(60-top*60/96, top), (60+top*60/96, top)] if top else [(60, 0)]
    vertices += [(120, 96), (66, 96), (66, 107), (54, 107), (54, 96), (-dx, 96),
                 (-dx, (60+dx)*96/60)]
    outline = np.rint((np.array(vertices) + [dx, dy]) * 1000 / [159, 119])
    evidence = dict(capture_ms=tick, hazard="none", box=[], gap=0, tip=[],
                    outline=outline.astype(int).ravel().tolist(), target="partial",
                    cropped=["left", "top"] if dy < 0 else ["left"])
    return s, validate_evidence(evidence, s), visible.sum() / shape.sum()


def look(plan, observation, remaining=2):
    s, evidence, _ = observation
    assert plan.recovery.inspect(evidence, physical=False, attended=False) is None
    return plan.options(s, assess, lambda: False, remaining=remaining, physical=False)


class CoverageTests(unittest.TestCase):
    def test_same_edges_opposite_progress_and_one_edge_regression(self):
        for position, expected, pct in [((-38, -29), "worse", 72.2),
                                        ((-10, -3), "better", 98.6),
                                        ((-38, 2), "worse", 80.8)]:
            with self.subTest(position=position):
                plan = CameraPlan(attended=False)
                first = tree(-24, -16, 1)
                self.assertAlmostEqual(first[2] * 100, 89.8, places=1)
                start = look(plan, first)
                option = start["options"][0]
                plan.moved(option)
                second = tree(*position, 2)
                self.assertAlmostEqual(second[2] * 100, pct, places=1)
                next_view = look(plan, second)
                coverage = next_view["coverage"]
                self.assertEqual(coverage["trend"], expected)
                self.assertAlmostEqual(coverage["relative_change_pct"],
                                       100 * (second[2] / first[2] - 1), delta=2)
                self.assertEqual(coverage["best_capture_ms"], 1 if expected == "worse" else 2)
                self.assertEqual(next_view["discouraged_directions"],
                                 [option["delta"]] if expected == "worse" else [])
                if second[1]["cropped"] == first[1]["cropped"]:
                    self.assertEqual(next_view["options"][0]["delta"] == option["delta"],
                                     expected == "better")
                self.assertEqual(next_view["clearance"], "unknown")
                self.assertTrue(all(not o["motion_permitted"] for o in next_view["options"]))
                json.dumps(next_view, allow_nan=False)

    def test_recovering_from_loss_does_not_replace_a_better_reference(self):
        plan = CameraPlan(attended=False)
        for i, (dx, dy) in enumerate([(-24, -16), (-38, -29), (-31, -22)], 1):
            view = look(plan, tree(dx, dy, i), remaining=3-i)
            if i < 3:
                plan.moved(view["options"][0])
        self.assertEqual(view["coverage"]["trend"], "better")
        self.assertEqual(view["coverage"]["vs_best"], "worse")
        self.assertEqual(view["coverage"]["best_capture_ms"], 1)
        self.assertFalse(view["options"])
        plan.reset_comparison()
        reset = look(plan, tree(-31, -22, 4))
        self.assertEqual(reset["coverage"]["best_capture_ms"], 4)
        self.assertIsNone(reset["edge_change"])
        self.assertFalse(reset["discouraged_directions"])

    def test_small_losses_accumulate_against_the_best_without_chaining(self):
        plan = CameraPlan(attended=False)
        for i in range(3):
            view = look(plan, tree(-24-2*i, -16-2*i, i+1))
            if i < 2:
                self.assertFalse(view["discouraged_directions"])
                plan.moved(view["options"][0])
        self.assertEqual(view["coverage"]["trend"], "similar")
        self.assertEqual(view["coverage"]["vs_best"], "worse")
        self.assertTrue(view["discouraged_directions"])

    def test_retreat_is_not_penalized_for_worsening_the_crop(self):
        plan = CameraPlan(attended=True, watch_strand=True)
        for i, (x, y) in enumerate([(-24, -16), (-38, -29)]):
            s, e, _ = tree(x, y, i+1)
            e.update(hazard="separate", gap=20+10*i, box=[640, 360, 700, 480])
            self.assertIsNone(plan.recovery.inspect(e, physical=False, attended=True))
            view = plan.options(s, assess, lambda: False, remaining=0, physical=False)
            if not i:
                plan.moved(dict(delta=[8, 0, 0, 0, 0, 0], image_shift_px=[4, 1]))
        self.assertEqual(view["coverage"]["trend"], "worse")
        self.assertFalse(view["discouraged_directions"])
        self.assertEqual(view["phase"], "alternate")

    def test_undecidable_or_stationary_pairs_do_not_claim_progress(self):
        for failure in ("unmeasured", "old", "expired", "no_outline", "flat", "replan", "mismatch"):
            with self.subTest(failure=failure):
                history = FramingHistory()
                start = tree(-24, -16, 1)
                history.observe(*start[:2], moved=False, cancelled=lambda: False)
                tick = {"old": 1, "expired": 300_002}.get(failure, 2)
                s, e, _ = tree(-10, -3, tick,
                               pose=1 if failure == "unmeasured" else 2)
                if failure == "no_outline":
                    e["outline"] = []
                if failure == "flat":
                    s["jpeg"] = sample()["jpeg"]
                if failure == "mismatch":
                    e["outline"] = [0, 0, 990, 0, 990, 990, 0, 990]
                info = history.observe(s, e, moved=failure != "replan", cancelled=lambda: False)
                self.assertEqual(info["trend"], "unknown")
                self.assertNotIn("relative_change_pct", info)
                self.assertEqual(info["best_capture_ms"], 1)

    def test_only_magnification_does_not_earn_new_coverage(self):
        before, e, _ = tree(-24, -16, 1)
        history = FramingHistory()
        history.observe(before, e, moved=False, cancelled=lambda: False)
        after = sample(2, measured=[2008]+[2000]*5, jpeg=before["jpeg"])
        # The whole already-visible portion gets larger from the clipped corner.
        scale = 1.06
        enlarged = dict(e, capture_ms=2, outline=[round(n*scale) for n in e["outline"]])
        matrix = np.array([[scale, 0, 0], [0, scale, 0]])
        with patch("adapters.skydive.framing_coverage.register", return_value=(matrix, 18)):
            info = history.observe(after, enlarged, moved=True, cancelled=lambda: False)
        self.assertEqual(info["trend"], "similar")
        self.assertEqual(info["best_capture_ms"], 1)

    def test_cancelled_match_does_not_change_memory(self):
        history = FramingHistory()
        history.observe(*tree(-24, -16, 1)[:2], moved=False, cancelled=lambda: False)
        before = history.last
        with self.assertRaises(InterruptedError):
            history.observe(*tree(-10, -3, 2)[:2], moved=True, cancelled=lambda: True)
        self.assertIs(history.last, before)
        self.assertIs(history.best, before)
