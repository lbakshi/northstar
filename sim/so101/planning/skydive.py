"""One offline SO-101 Practice preview for Skydive, with no command path."""

import base64
from dataclasses import asdict
import json
import os
from pathlib import Path
import select
import subprocess
import sys
from time import monotonic

import numpy as np

from ..practice import JOINTS
from ..twin.profile import model_angles_deg
from . import PROFILE, plan, run_scene
from .bench import Post, model_for, rollout
from .viewpoints import WristViewpoints

ROOT = Path(__file__).resolve().parents[3]
SURFACE_PYTHON = ROOT / "adapters/vision/Saved/venv/bin/python"
SURFACE_TIMEOUT_S = 5
SURFACE_MAX_BYTES = 2_000_000


def _read_snapshot(pipe, deadline):
    """Read one bounded JSON line from a separate image-only process."""
    data = bytearray()
    while True:
        wait = deadline - monotonic()
        if wait <= 0 or not select.select([pipe], [], [], wait)[0]:
            raise TimeoutError("Surface reconstruction timed out")
        chunk = os.read(pipe.fileno(), 65536)
        if not chunk:
            raise ValueError("Surface reconstruction stopped")
        data.extend(chunk)
        if len(data) > SURFACE_MAX_BYTES:
            raise ValueError("Surface reconstruction exceeded its reply limit")
        if b"\n" in chunk:
            if not data.endswith(b"\n") or data.count(b"\n") != 1:
                raise ValueError("Invalid surface reply")
            return json.loads(data)


def _surface_snapshots(frames):
    """Return one optional relative snapshot per exposure, ending a failed run."""
    results = []
    if not frames:
        return results
    if not SURFACE_PYTHON.is_file():
        return [(None, "Surface reconstruction unavailable")] * len(frames)
    process = None
    try:
        process = subprocess.Popen(
            [str(SURFACE_PYTHON), "-B", "-m", "sim.workspace.reconstruction.practice"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            cwd=ROOT,
        )
        for frame in frames:
            request = dict(camera=asdict(frame.camera), at_ms=frame.at_ms,
                           time_source=frame.time_source,
                           jpeg_base64=base64.b64encode(frame.jpeg).decode("ascii"))
            process.stdin.write((json.dumps(request, separators=(",", ":")) + "\n").encode())
            process.stdin.flush()
            snapshot = _read_snapshot(process.stdout, monotonic() + SURFACE_TIMEOUT_S)
            if (type(snapshot) is not dict or snapshot.get("simulation") is not True
                    or snapshot.get("motion_permitted") is not False
                    or type(snapshot.get("at_ms")) is not int
                    or snapshot["at_ms"] != frame.at_ms
                    or snapshot.get("vehicle_id") != frame.camera.vehicle_id
                    or snapshot.get("camera_id") != frame.camera.camera_id
                    or snapshot.get("calibration") != frame.camera.calibration
                    or snapshot.get("units") != "initial_baseline"
                    or snapshot.get("frame") != "first_camera_right_down_forward"):
                raise ValueError("Unpaired surface reply")
            results.append((snapshot, None))
    except (OSError, ValueError, TimeoutError, TypeError, BrokenPipeError):
        results.extend([(None, "Surface reconstruction unavailable")] *
                       (len(frames) - len(results)))
    finally:
        if process is not None:
            try:
                process.stdin.close()
            except OSError:
                pass
            try:
                process.wait(timeout=.5)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:
                    process.wait(timeout=.5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=1)
            process.stdout.close()
    return results


def _viewpoint_decisions(frames, views, surfaces):
    """Request advisory observations after the independent route has finished."""
    try:
        selector = WristViewpoints(budget=4)
    except ValueError:
        return [(None, "Viewpoint suggestion unavailable")] * len(frames)
    decisions = []
    for frame, view, (surface, _) in zip(frames, views, surfaces):
        try:
            decision = selector.observe(frame, view["measured_deg"], frame.at_ms, surface=surface)
            if (type(decision) is not dict or decision.get("simulation") is not True
                    or decision.get("motion_permitted") is not False
                    or type(decision.get("at_ms")) is not int
                    or decision["at_ms"] != frame.at_ms
                    or decision.get("vehicle_id") != frame.camera.vehicle_id
                    or decision.get("camera_id") != frame.camera.camera_id
                    or decision.get("calibration") != frame.camera.calibration
                    or decision.get("measured_deg") != view["measured_deg"]):
                raise ValueError("Unpaired viewpoint reply")
            decisions.append((decision, None))
        except (ValueError, TypeError, KeyError):
            decisions.extend([(None, "Viewpoint suggestion unavailable")] *
                             (len(frames) - len(decisions)))
            break
    return decisions


def preview(request):
    """Return a simulated route and sampled measured poses for one fixture."""
    if type(request) is not dict or not {"scene"} <= request.keys() <= {"scene", "goal_counts"}:
        raise ValueError("Expected a scene and optional goal_counts")
    scene = request["scene"]
    if type(scene) is not str or scene not in (*PROFILE["scenes"], *PROFILE["wrist"]["layouts_xy_mm"]):
        raise ValueError("Unknown Practice scene")
    has_counts = "goal_counts" in request
    counts = request.get("goal_counts")
    if has_counts:
        if scene not in PROFILE["scenes"]:
            raise ValueError("Wrist scenes have a fixed goal")
        if type(counts) is not list or len(counts) != 6 or any(type(n) is not int for n in counts):
            raise ValueError("Expected six integer goal counts")

    measurements = {}
    images = []
    wrist_frames = []

    def sample(model, data, phase):
        at_ms = round(data.time * 1000)
        if at_ms % 40 and phase not in ("start", "endpoint", "recheck"):
            return
        measurements[at_ms] = dict(
            at_ms=at_ms,
            measured_deg=np.degrees(data.qpos).round(5).tolist(),
            tool_mm=(data.site("gripperframe").xpos * 1000).round(3).tolist(),
            phase=phase,
        )

    def on_frame(frame):
        wrist_frames.append(frame)
        images.append(dict(at_ms=frame.at_ms, image="data:image/jpeg;base64," +
                           base64.b64encode(frame.jpeg).decode("ascii")))

    if scene in PROFILE["wrist"]["layouts_xy_mm"]:
        start = PROFILE["wrist"]["start_deg"]
        goal = PROFILE["wrist"]["goal_deg"]
        report = run_scene(scene, sample=sample, on_frame=on_frame)
    elif not has_counts:
        fixture = PROFILE["scenes"][scene]
        start, goal = fixture["start_deg"], fixture["goal_deg"]
        report = run_scene(scene, sample=sample)
    else:
        fixture = PROFILE["scenes"][scene]
        posts = [Post(**entry) for entry in fixture["posts"]]
        start = fixture["start_deg"]
        goal = model_angles_deg(model_for(posts), counts).tolist()
        report = plan(start, goal, posts)
        if report["reason"] == "planned":
            result = rollout(model_for(posts), report["route_deg"], sample=sample)
            report.update(reason=result["reason"], execution=result)
        report["scene"] = scene

    if wrist_frames:
        views = report["views"]
        if (len(wrist_frames) == len(views) == len(images)
                and all(frame.at_ms == view["at_ms"]
                        and frame.camera.camera_id == view["camera_id"]
                        and frame.camera.calibration == view["calibration"]
                        and frame.camera.vehicle_id == PROFILE["arm_id"]
                        and frame.time_source == "synthetic"
                        for frame, view in zip(wrist_frames, views))):
            surfaces = _surface_snapshots(wrist_frames)
            viewpoints = _viewpoint_decisions(wrist_frames, views, surfaces)
            for image, view, (surface, surface_error), (viewpoint, viewpoint_error) in zip(
                    images, views, surfaces, viewpoints):
                image.update(measured_deg=view["measured_deg"], surface=surface,
                             viewpoint=viewpoint, surface_error=surface_error,
                             viewpoint_error=viewpoint_error)
        else:
            for image in images:
                image.update(measured_deg=start if image["at_ms"] == 0 else None,
                             surface=None, viewpoint=None,
                             surface_error="Unpaired wrist observation",
                             viewpoint_error="Unpaired wrist observation")

    # The planning report's numeric sample count describes search work.
    search_samples = report.pop("samples", None)
    report.setdefault("posts", [])
    report.setdefault("direct_obstruction", None)
    report.setdefault("joints", JOINTS)
    report.setdefault("clearance_mm", PROFILE["clearance_mm"])
    report.update(start_deg=start, goal_deg=goal,
                  search_samples=search_samples,
                  samples=[measurements[ms] for ms in sorted(measurements)], images=images)
    return report


def main():
    try:
        payload = sys.stdin.read(4097)
        if len(payload) > 4096:
            raise ValueError("Practice request too large")
        request = json.loads(payload, parse_constant=lambda _: (_ for _ in ()).throw(
            ValueError("Invalid JSON number")))
        result = preview(request)
        print(json.dumps(result, allow_nan=False))
        return 0
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
        print(json.dumps({"error": str(error)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
