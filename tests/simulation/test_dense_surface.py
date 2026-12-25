"""Measured-camera stereo, historical surfaces and read-only companion handoff."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from adapters.skydive import dense_surface, surface_preview
from adapters.skydive.environment_agent import around_task, library_at, locked
from adapters.skydive.environment_library import _surface_valid
from adapters.skydive.saved_scene import snapshot
from adapters.skydive.task_scene import TaskScene
from adapters.skydive.wrist_geometry import FOCAL, HEIGHT, PRINCIPAL, WIDTH, View


STAMP = 1_700_000_000_000


def plane():
    # Rectified lateral pair, disparity = 12 px for a 30 mm translation.
    rgb = np.random.default_rng(77).integers(0, 255, (HEIGHT, WIDTH, 3), np.uint8)
    shifted = np.zeros_like(rgb)
    shifted[:, :-12] = rgb[:, 12:]
    shifted[:, 66:88] = 0  # No source evidence for this strip.
    a = View(STAMP, np.zeros(3), np.eye(3), rgb, np.zeros(6))
    b = replace(a, capture=STAMP + 450, eye=np.array([30., 0., 0.]), rgb=shifted)
    return a, b


class DenseStereo(unittest.TestCase):
    def test_metric_plane_exact_colors_and_gap(self):
        a, b = plane()
        result = dense_surface.reconstruct(a, b)
        self.assertTrue(_surface_valid(result))
        points = np.asarray(result["vertices"])
        faces = np.asarray(result["triangles"])
        self.assertGreater(len(faces), 4500)
        self.assertTrue((points[:, 6] == b.capture).all())
        np.testing.assert_allclose(points[:, 2], 30 * FOCAL / 12, atol=4)
        x, y = np.rint((points[:, :2] - b.eye[:2]) * FOCAL / points[:, 2:3] + PRINCIPAL).astype(int).T
        np.testing.assert_array_equal(points[:, 3:6], b.rgb[y, x])
        self.assertFalse(((x[faces].min(1) < 70) & (x[faces].max(1) > 84)).any())
        self.assertFalse(((x > 70) & (x < 84)).any())

    def test_uninformative_and_unpaired_views_leave_space_unknown(self):
        a, b = plane()
        for invalid in (replace(b, eye=a.eye), replace(b, eye=np.array([5., 0., 0.])),
                        replace(b, capture=a.capture), replace(b, capture=a.capture + 12_001),
                        replace(b, eye=np.array([251., 0., 0.])), replace(b, rgb=a.rgb),
                        replace(b, rgb=np.zeros_like(a.rgb)),
                        replace(b, rgb=np.random.default_rng(4).integers(0, 255, a.rgb.shape, np.uint8))):
            self.assertIsNone(dense_surface.reconstruct(a, invalid))

    def test_rigid_pose_transforms_surface_in_the_base_frame(self):
        a, b = plane()
        turn = np.array([[0., 0., 1.], [0., 1., 0.], [-1., 0., 0.]])
        offset = np.array([48., -90., 150.])
        base = dense_surface.reconstruct(a, b)
        transformed = dense_surface.reconstruct(
            *(replace(v, axes=turn, eye=turn @ v.eye + offset) for v in (a, b)))
        self.assertEqual(transformed["triangles"], base["triangles"])
        np.testing.assert_allclose(np.array(transformed["vertices"])[:, :3],
                                   np.array(base["vertices"])[:, :3] @ turn.T + offset, atol=1)

    def test_overlap_replaces_old_layer_while_out_of_view_faces_remain_fixed(self):
        _, b = plane()
        def patch_at(x, stamp):
            return dict(vertices=[[x+i, j, 400, 61, 81, 111, stamp] for i, j in
                                  ((0, 0), (4, 0), (4, 4))], triangles=[[0, 1, 2]])
        latest = patch_at(30, b.capture)
        older = patch_at(30, STAMP)
        self.assertEqual(dense_surface.combine(older, latest, b), latest)
        distant = patch_at(-800, STAMP)
        merged = dense_surface.combine(distant, latest, b)
        self.assertEqual(merged["vertices"], distant["vertices"] + latest["vertices"])
        self.assertEqual(merged["triangles"], [[0, 1, 2], [3, 4, 5]])
        self.assertTrue(_surface_valid(merged))

    def test_vertex_limit_keeps_whole_newest_faces(self):
        _, view = plane()
        def sheet(x, stamp):
            return dict(vertices=[[x+i, j, 400, 60, 80, 110, stamp]
                                  for j in range(70) for i in range(70)],
                        triangles=[[n, n+1, n+70] for n in range(69*70) if n % 70 < 69])
        older, newest = sheet(-800, STAMP), sheet(30, view.capture)
        merged = dense_surface.combine(older, newest, view)
        self.assertTrue(_surface_valid(merged))
        self.assertLessEqual(len(merged['vertices']), 8192)
        stamps = [merged['vertices'][face[0]][6] for face in merged['triangles']]
        self.assertEqual(stamps.count(view.capture), len(newest['triangles']))
        self.assertGreater(stamps.count(STAMP), 0)


class DenseLifecycle(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.a, self.b = plane()

    def test_preview_then_archive_then_restart_and_clear(self):
        def sample(v):
            return dict(id=scene.store.identity["device_id"], state="Holding", capture=v.capture)
        with around_task(self.root):
            scene = TaskScene(physical=True, root=self.root)
            # Early shorter-baseline estimates may be displayed but cannot
            # vote for an environment or for motion, even after task exit.
            early = replace(self.b, capture=STAMP + 100, eye=self.b.eye / 3,
                            rgb=np.roll(self.a.rgb, -4, axis=1))
            with patch.object(scene.geometry, "view", side_effect=[self.a, early, self.b]):
                scene.observe(sample(self.a))
                short = scene.observe(sample(early))
                preview = snapshot(self.root)
                self.assertTrue(preview["preview"])
                self.assertTrue(preview["scene"]["surface"]["triangles"])
                self.assertEqual(preview["scene"]["points"], [])
                self.assertEqual(short["point_count"], 0)
                self.assertEqual(scene.library.heads(), {})
                with patch.object(surface_preview, "show", side_effect=OSError):
                    summary = scene.observe(sample(self.b))
            self.assertFalse(summary["motion_permitted"])
            self.assertNotIn("surface", summary)
            self.assertLess(summary["point_count"], 161)
            self.assertLess(summary["point_count"], len(scene.surface["vertices"]))
            self.assertTrue(snapshot(self.root)["preview"])
        self.assertEqual(list(self.root.glob("preview-*")), [])
        result = snapshot(self.root)
        self.assertEqual(result["status"], "saved")
        self.assertEqual(result["scene"]["surface"], scene.surface)
        self.assertEqual(result["scene"]["points"], scene.rows)
        self.assertNotIn("preview", result)
        self.assertEqual(TaskScene(physical=True, root=self.root).rows, scene.rows)
        library_at(self.root).clear()
        self.assertEqual(snapshot(self.root)["status"], "empty")

    def test_unlocked_preview_or_interruption_cannot_resurrect_geometry(self):
        library = library_at(self.root)
        with self.assertRaises(InterruptedError):
            with around_task(self.root):
                surface_preview.show(library, dense_surface.reconstruct(self.a, self.b))
                path, = self.root.glob("preview-*")
                data = path.read_bytes()
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                raise InterruptedError()
        self.assertFalse(path.exists())
        path.write_bytes(data)
        path.chmod(0o600)
        with locked(self.root, wait=False):
            self.assertIsNone(snapshot(self.root)["scene"])
        self.assertEqual(snapshot(self.root)["status"], "empty")
