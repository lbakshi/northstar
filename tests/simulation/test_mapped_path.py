"""Synthetic nominal scene checks for proposed short wrist movements."""

import json
import math
import unittest

import mujoco as mj
import numpy as np

from adapters.skydive.mapped_path import MappedPath, MAP_MARGIN_MM
from sim.so101.twin.profile import model_angles_deg


CAPTURE = 1_700_000_000_000


def sample():
    counts = [2000] * 6
    return dict(id="so101-bench-01", state="Holding", busy=[], faults=[False]*6,
                capture=CAPTURE, ms=CAPTURE-2, row=[counts.copy(), counts.copy()],
                bounds=[[-24, 24]] * 5 + [[0, 0]])


class MappedPathTests(unittest.TestCase):
    def setUp(self):
        self.screen = MappedPath()
        self.sample = sample()
        self.delta = [24, 0, 0, 0, 0, 0]

    def point_at(self, geom, *, pan=2012, age=CAPTURE-600):
        counts = [2000]*6
        counts[0] = pan
        self.screen.data.qpos[:] = np.radians(model_angles_deg(self.screen.model, counts))
        mj.mj_fwdPosition(self.screen.model, self.screen.data)
        xyz = self.screen.data.geom_xpos[geom] * 1000
        return [*[round(float(v), 3) for v in xyz], 60, 90, 120, age]

    def test_empty_and_distant_maps_cannot_certify_clearance(self):
        empty = self.screen.assess(self.sample, self.delta, [])
        self.assertFalse(empty["blocked"])
        self.assertIsNone(empty["nearest_mm"])
        self.assertEqual(empty["clearance"], "unknown")
        self.assertGreater(empty["camera_shift_mm"], 0)
        self.assertEqual(len(empty["image_shift_px"]), 2)
        self.assertTrue(all(math.isfinite(v) for v in empty["image_shift_px"]))
        self.assertEqual(set(empty["edge_gain_px"]), {"left", "right", "top", "bottom"})
        self.assertTrue(all(math.isfinite(v) for v in empty["edge_gain_px"].values()))
        far = self.screen.assess(self.sample, self.delta,
                                 [[2000, 2000, 2000, 60, 90, 120, CAPTURE-120_000]])
        self.assertFalse(far["blocked"])
        self.assertGreater(far["nearest_mm"], MAP_MARGIN_MM)
        self.assertEqual(far["clearance"], "unknown")
        json.dumps(far, allow_nan=False)

    def test_edge_predictions_reflect_scale_and_unknown_depth(self):
        up = self.screen.assess(self.sample, [24, 0, 0, 0, 0, 0], [])
        down = self.screen.assess(self.sample, [-24, 0, 0, 0, 0, 0], [])
        self.assertFalse(up["blocked"] or down["blocked"])
        self.assertLess(up["edge_gain_px"]["top"], 0)
        self.assertGreater(up["edge_gain_px"]["bottom"], 0)
        self.assertGreater(down["edge_gain_px"]["top"], 0)
        self.assertLess(down["edge_gain_px"]["bottom"], 0)
        # The edge prediction also captures scale changes and depth sensitivity.
        self.assertNotAlmostEqual(up["edge_gain_px"]["left"],
                                  -up["edge_gain_px"]["right"], delta=.5)
        self.assertEqual(up["clearance"], "unknown")

    def test_moving_link_camera_and_jaw_points_veto(self):
        for body in ("upper_arm", "moving_jaw_so101_v1"):
            with self.subTest(body=body):
                geom = next(i for i in self.screen.moving
                            if self.screen.model.geom_bodyid[i] == self.screen.model.body(body).id)
                result = self.screen.assess(self.sample, self.delta, [self.point_at(geom)])
                self.assertTrue(result["blocked"])
                self.assertLessEqual(result["nearest_mm"], MAP_MARGIN_MM)
                self.assertEqual(result["clearance"], "unknown")
        camera = self.screen.model.geom("camera-housing").id
        self.assertTrue(self.screen.assess(self.sample, self.delta,
                                           [self.point_at(camera)])["blocked"])

    def test_local_mesh_bounds_enclose_every_collision_vertex(self):
        model = self.screen.model
        for geom in self.screen.moving:
            if model.geom_type[geom] != mj.mjtGeom.mjGEOM_MESH:
                continue
            mesh = model.geom_dataid[geom]
            start = model.mesh_vertadr[mesh]
            vertices = model.mesh_vert[start:start+model.mesh_vertnum[mesh]]
            center, extent = model.geom_aabb[geom, :3], model.geom_aabb[geom, 3:]
            self.assertTrue(np.all(np.abs(vertices-center) <= extent+1e-6), geom)

    def test_old_point_can_veto_future_point_is_rejected(self):
        camera = self.screen.model.geom("camera-housing").id
        old = self.point_at(camera, age=CAPTURE-86_400_000)
        self.assertTrue(self.screen.assess(self.sample, self.delta, [old])["blocked"])
        rejected = self.screen.assess(self.sample, self.delta, [[*old[:6], CAPTURE+1]])
        self.assertTrue(rejected["blocked"])
        self.assertEqual(rejected["clearance"], "unknown")

    def test_hazards_from_more_than_one_map_page_remain_effective(self):
        far = [[2000, 2000, 2000, 60, 90, 120, CAPTURE]] * 4096
        report = self.screen.assess(self.sample, self.delta, far + far[:1])
        self.assertFalse(report["blocked"])
        near = self.point_at(self.screen.model.geom("camera-housing").id)
        self.assertTrue(self.screen.assess(self.sample, self.delta, far + [near])["blocked"])

    def test_mismatched_pose_time_bounds_and_jaw_commands_fail_closed(self):
        for mutation in (
            lambda s: s.update(ms=CAPTURE-26),
            lambda s: s["row"][0].__setitem__(0, 1990),
            lambda s: s.update(id="other-arm"),
            lambda s: s.update(state="Moving"),
            lambda s: s["bounds"].__setitem__(0, [0, 0]),
        ):
            with self.subTest(mutation=mutation):
                state = sample()
                mutation(state)
                self.assertTrue(self.screen.assess(state, self.delta, [])["blocked"])
        self.assertTrue(self.screen.assess(sample(), [0, 0, 0, 0, 0, 1], [])["blocked"])
        self.assertTrue(self.screen.assess(sample(), [25, 0, 0, 0, 0, 0], [])["blocked"])
        self.assertTrue(self.screen.assess(sample(), self.delta,
                                           [[float("nan"), 0, 0, 1, 1, 1, CAPTURE]])["blocked"])

    def test_rehearsal_relative_capture_and_sparse_history(self):
        state = sample()
        state["simulation"] = True
        state["capture"] = 0
        state.pop("ms")
        self.assertFalse(self.screen.assess(state, self.delta,
                                            [[2000, 2000, 2000, 60, 90, 120, 0]])["blocked"])
        self.assertTrue(self.screen.assess(state, self.delta,
                                           [[2000, 2000, 2000, 60, 90, 120, 1]])["blocked"])


if __name__ == "__main__":
    unittest.main()
