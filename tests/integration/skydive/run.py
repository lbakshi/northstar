"""Run the local Practice site, then check the exact images seen in the browser."""

import argparse
import base64
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import runpy
import subprocess
import sys
from threading import Thread
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SITE = ROOT / "adapters/skydive"
sys.path.insert(0, str(ROOT))

from interfaces.observations.camera import Camera, Exposure
from sim.workspace.reconstruction.practice import PracticeSurfaces


def check_mapping(run, lens):
    """Each preview starts a new clock. Only its decision JPEGs enter mapping."""
    surface = PracticeSurfaces()
    assert run["arm_id"] == lens.vehicle_id
    frames = run["frames"]
    assert frames and frames[0]["at_ms"] == 0
    for i, image in enumerate(frames):
        assert image["camera_id"] == lens.camera_id
        assert image["calibration"] == lens.calibration
        assert not i or image["at_ms"] > frames[i - 1]["at_ms"]
        prefix = "data:image/jpeg;base64,"
        assert image["image"].startswith(prefix)
        jpeg = base64.b64decode(image["image"][len(prefix):], validate=True)
        frame = Exposure(lens, image["at_ms"], "synthetic", jpeg)
        snapshot = surface.update(frame)
        assert snapshot == image["surface"], (run["scene"], frame.at_ms, "surface mismatch")
        assert snapshot["simulation"] is True and snapshot["motion_permitted"] is False
        assert snapshot["at_ms"] == image["at_ms"]
        assert snapshot["frame"] == "first_camera_right_down_forward"
        assert snapshot["units"] == "initial_baseline"
        count = snapshot["patch_count"]
        assert len(base64.b64decode(snapshot["patches_b64"], validate=True)) == count * 40
        if i == 0:
            assert snapshot["landmark_count"] == count == 0
        if not count:
            assert snapshot["reason"], "Unresolved depth needs an explanation"
    if len(frames) > 1:
        assert snapshot["landmark_count"] > 0 and count > 0, run["scene"]
    print(run["scene"], len(frames), "image," if len(frames) == 1 else "images,",
          snapshot["landmark_count"], "landmarks,", count, "supported patches.",
          snapshot["reason"], flush=True)


class PracticeServer(ThreadingHTTPServer):
    """Run the real --practice entry point on an OS-assigned port."""

    def __init__(self, address, handler):
        assert address[0] == "127.0.0.1"
        super().__init__((address[0], 0), handler)

    def serve_forever(self):
        thread = Thread(target=super().serve_forever, daemon=True)
        thread.start()
        try:
            args = ["node", str(HERE / "browser.mjs"), str(self.server_port)]
            preview = None
            if self.tree:
                simulator = ROOT / "sim/so101/Saved/venv/bin/python"
                preview = subprocess.run(
                    [str(simulator), "-B", str(HERE / "check_tree.py")],
                    cwd=ROOT, stdout=subprocess.PIPE, text=True, timeout=330, check=True,
                ).stdout
                args.append("--tree")
            check = subprocess.run(args, input=preview, cwd=ROOT, stdout=subprocess.PIPE,
                                   text=True, timeout=240, check=True)
        finally:
            self.shutdown()
            thread.join()
            self.server_close()
        response = json.loads(check.stdout)
        runs = response["runs"]
        assert [r["scene"] for r in runs] == [
            "wrist", "wrist-clear", "wrist-hidden", "wrist-occluded"
        ]
        lens = Camera(**json.loads((ROOT / "adapters/vision/wrist-v1.json").read_text()))
        assert Camera(**response["lens"]) == lens
        for run in runs:
            check_mapping(run, lens)
        simulator = ROOT / "sim/so101/Saved/venv/bin/python"
        subprocess.run(
            [str(simulator), "-B", str(HERE / "check_views.py")], cwd=ROOT,
            input=json.dumps(runs, allow_nan=False), text=True, check=True, timeout=60,
        )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    if not (SITE / "practice.js").is_file():
        raise SystemExit("This checkout does not yet include Skydive Practice")
    parser = argparse.ArgumentParser()
    parser.add_argument("--tree", action="store_true",
                        help="Also use signed-in Codex decisions on synthetic tree images")
    PracticeServer.tree = parser.parse_args().tree
    script = str(SITE / "server.py")
    sys.path.insert(0, str(SITE))
    with patch("http.server.ThreadingHTTPServer", PracticeServer), patch.object(
        sys, "argv", [script, "--practice"]
    ):
        runpy.run_path(script, run_name="__main__")
