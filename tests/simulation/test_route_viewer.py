"""Headless checks for the optional route display."""

from io import BytesIO, StringIO
import unittest
from unittest.mock import MagicMock, patch

import mujoco as mj
from PIL import Image

from interfaces.observations.camera import Exposure
from sim.so101.planning import run_scene
from sim.so101.planning.bench import Post, model_for
from sim.so101.planning.viewer import LiveView
from sim.so101.planning.wrist import LENS


class LiveViewTest(unittest.TestCase):
    def test_mirrors_rollout_into_independent_model_and_data(self):
        model = model_for([Post(205, 0, 12, 260)])
        data = mj.MjData(model)
        viewer = MagicMock()
        viewer.is_running.return_value = True
        with (patch("sim.so101.planning.viewer.mj.viewer.launch_passive",
                    return_value=viewer) as launch,
              patch("sim.so101.planning.viewer.time.sleep") as sleep):
            with LiveView("Post route") as sample:
                sample(model, data, "start")
                shown_model, shown_data = launch.call_args.args
                self.assertIsNot(shown_model, model)
                self.assertIsNot(shown_data, data)
                self.assertFalse(launch.call_args.kwargs["show_left_ui"])
                self.assertFalse(launch.call_args.kwargs["show_right_ui"])
                self.assertEqual(viewer.sync.call_count, 1)
                self.assertEqual(viewer.set_texts.call_args.args[0][2:],
                                 ("Post route", "start  0.00 s"))
                viewer.sync.side_effect = lambda: shown_model.geom_rgba.__setitem__((0, 0), 0.01)
                data.time = 0.01
                sample(model, data, "ramp")
                self.assertEqual(viewer.sync.call_count, 1)
                data.time = 0.05
                data.qpos[0] = 0.1
                sample(model, data, "ramp")
                self.assertEqual(viewer.sync.call_count, 2)
                self.assertAlmostEqual(shown_data.qpos[0], 0.1)
                self.assertAlmostEqual(shown_data.time, 0.05)
                self.assertNotEqual(shown_model.geom_rgba[0, 0], model.geom_rgba[0, 0])
                sample(model, data, "endpoint")
                self.assertEqual(viewer.sync.call_count, 3)
            viewer.close.assert_called_once()
            sleep.assert_called()

    def test_context_without_rollout_never_launches(self):
        with patch("sim.so101.planning.viewer.mj.viewer.launch_passive") as launch:
            with LiveView("No route"):
                pass
        launch.assert_not_called()

    def test_only_decision_frames_refresh_the_wrist_inset(self):
        model = model_for([])
        data = mj.MjData(model)
        stream = BytesIO()
        Image.new("RGB", (800, 600), "blue").save(stream, format="JPEG")
        display = LiveView("Wrist")
        with (patch("sim.so101.planning.viewer.mj.viewer.launch_passive") as launch,
              patch("sim.so101.planning.viewer.time.sleep"),
              display as sample):
            display.wrist(Exposure(LENS, 0, "synthetic", stream.getvalue()))
            sample(model, data, "start")
            viewer = launch.return_value
            rect, rgb = viewer.set_images.call_args.args[0]
            self.assertEqual(rgb.shape, (rect.height, rect.width, 3))
            self.assertIn("0.000 s", viewer.set_texts.call_args.args[0][2])
            data.time = .5
            sample(model, data, "endpoint")
            viewer.set_images.assert_called_once()
            display.wrist(Exposure(LENS, 500, "synthetic", stream.getvalue()))
            sample(model, data, "recheck")
            self.assertEqual(viewer.set_images.call_count, 2)
            self.assertIn("0.500 s", viewer.set_texts.call_args.args[0][2])

    def test_closed_window_does_not_stop_offline_rollout(self):
        viewer = MagicMock()
        viewer.is_running.return_value = False
        with patch("sim.so101.planning.viewer.mj.viewer.launch_passive", return_value=viewer) as launch:
            with LiveView("Closed") as sample:
                report = run_scene("direct", sample=sample)
        self.assertEqual(report["reason"], "reached")
        self.assertGreater(report["execution"]["steps"], 0)
        launch.assert_called_once()
        viewer.sync.assert_not_called()
        viewer.close.assert_called_once()

    def test_display_failure_does_not_stop_offline_rollout(self):
        with (patch("sim.so101.planning.viewer.mj.viewer.launch_passive",
                    side_effect=RuntimeError("display unavailable")) as launch,
              patch("sys.stderr", new_callable=StringIO) as stderr):
            with LiveView("Unavailable") as sample:
                report = run_scene("direct", sample=sample)
            self.assertIn("display unavailable", stderr.getvalue())
        self.assertEqual(report["reason"], "reached")
        launch.assert_called_once()


if __name__ == "__main__":
    unittest.main()
