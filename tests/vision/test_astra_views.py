"""A wrist image is sufficient; an optional aligned image may improve its map."""

from base64 import b64encode
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from adapters.vision.astra_views import summarize
from sim.workspace.camera_scene import jpeg


PROFILE = json.loads(Path(__file__).parents[2].joinpath(
    "adapters/vision/wrist-v1.json").read_text())


def frames():
    return [
        {"id": PROFILE["vehicle_id"], "capture": stamp, "source": "synthetic",
         "jpeg": b64encode(jpeg(x, focal=PROFILE["fx"])).decode("ascii")}
        for stamp, x in ((0, 0), (200, .45), (400, .8))
    ]


def extra(x=.5):
    return {
        "camera": dict(PROFILE, camera_id="fixture-side",
                       calibration="synthetic:aligned-fixture-v1"),
        "capture": 350, "source": "synthetic",
        "jpeg": b64encode(jpeg(x, focal=PROFILE["fx"])).decode("ascii"),
    }


class AstraViewsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wrist = frames()
        cls.baseline = summarize(cls.wrist)

    def test_optional_aligned_camera_improves_wrist_summary(self):
        paired = deepcopy(self.wrist)
        paired[-1]["extra"] = extra()
        result = summarize(paired)
        self.assertEqual(result["at_ms"], paired[-1]["capture"])
        self.assertEqual(result["status"], "mapped")
        self.assertEqual(result["frame"], self.baseline["frame"])
        self.assertEqual(result["units"], "initial_baseline")
        self.assertFalse(result["motion_permitted"])
        self.assertEqual(set(result), set(self.baseline))
        self.assertGreater(result["tracked_features"], self.baseline["tracked_features"])
        self.assertNotIn("camera", result)
        json.dumps(result, allow_nan=False)

    def test_bad_or_untrusted_extra_preserves_wrist_only_output(self):
        invalid = [
            None, [], {}, {"camera": {}},
            dict(extra(), capture=100),
            dict(extra(), capture=400),
            dict(extra(), capture=149),
            dict(extra(), source="capture"),
            dict(extra(), camera=dict(extra()["camera"], calibration="nominal unverified")),
            dict(extra(), camera=dict(extra()["camera"], camera_id="wrist")),
            dict(extra(), camera=dict(extra()["camera"], fx=0)),
            dict(extra(), jpeg="%%bad-base64%%"),
            dict(extra(), jpeg=b64encode(b"not a JPEG").decode("ascii")),
        ]
        for value in invalid:
            with self.subTest(value=str(value)[:80]):
                paired = deepcopy(self.wrist)
                paired[-1]["extra"] = value
                self.assertEqual(summarize(paired), self.baseline)

    def test_unregistered_or_wrist_degrading_extra_is_ignored(self):
        for x in (.7, 100):
            with self.subTest(x=x):
                paired = deepcopy(self.wrist)
                paired[-1]["extra"] = extra(x)
                self.assertEqual(summarize(paired), self.baseline)

    def test_original_json_list_stdin_and_output_contract(self):
        command = [sys.executable, "-B", "-m", "adapters.vision.astra_views"]
        process = subprocess.run(command, input=json.dumps(self.wrist), text=True,
                                 capture_output=True, check=True)
        self.assertEqual(json.loads(process.stdout), self.baseline)
        self.assertFalse(process.stderr)

    def test_wrist_frame_remains_required(self):
        with self.assertRaisesRegex(ValueError, "one to five wrist frames"):
            summarize([])
        with self.assertRaisesRegex(ValueError, "Unexpected camera identity"):
            summarize([dict(self.wrist[0], id="side-camera")])


if __name__ == "__main__":
    unittest.main()
