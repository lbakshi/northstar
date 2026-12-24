"""Live-only SO-101 wrist observations. No servo writes or historical image import."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET

import numpy as np

from . import so101, so101_observe, so101_pi_read

ROOT = Path(__file__).resolve().parents[2]
WIDTH, HEIGHT = 800, 600
# B0033 V3 optical center and nominal 25 degree tilt in the MJCF gripper frame.
EYE_MM = np.array([2.5, 65.745, -3.732])
TILT = np.deg2rad(25)
FOCAL = WIDTH / (2*np.tan(np.deg2rad(53.5/2)))
OPTICS = np.array([[1, 0, 0], [0, -np.cos(TILT), -np.sin(TILT)],
                   [0, np.sin(TILT), -np.cos(TILT)]])
CENTER = np.array([(WIDTH-1)/2, (HEIGHT-1)/2])


def vector(node, attr):
    return np.fromstring(node.attrib[attr], sep=" ")


def rotation(body):
    q = vector(body, "quat")
    w, x, y, z = q/np.linalg.norm(q)
    m = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + 2*w*m + 2*m@m


class ArmGeometry:
    """Provisional FK from the measured encoder frame to the upright base, mm."""

    def __init__(self, arm):
        profile = so101.load(ROOT/"sim/so101/twin/bench-v1.json")
        if (arm["arm_id"] != profile["arm_id"] or arm["joints"] != profile["saved"]
                or arm["counts_per_turn"] != profile["counts_per_turn"]):
            raise ValueError("Bench model and encoder calibration differ")
        self.profile = profile
        body = ET.parse(ROOT/"sim/skyarm/upstream/arm.xml").find(".//body[@name='base']")
        self.chain = []
        for name in so101.JOINTS:
            body = body.find("body")
            joint = body.find("joint")
            if joint.get("name") != name or not np.array_equal(vector(joint, "axis"), [0, 0, 1]):
                raise ValueError("Unexpected arm geometry")
            self.chain.append((name, vector(body, "pos")*1000, rotation(body)))

    def pose(self, counts):
        p = self.profile
        pos, rot = np.zeros(3), np.eye(3)
        result = dict(joint_xyz_mm={}, angle_deg={}, measured_counts=dict(counts))
        for i, (name, shift, neutral) in enumerate(self.chain):
            value = counts[name]
            limits = p["saved"][name]
            if type(value) is not int or not limits["range_min"] <= value <= limits["range_max"]:
                raise ValueError("Invalid measured position")
            a = p["assumptions"]
            deg = (a["model_deg_at_center"][i] + a["positive_count_direction"][i]
                   * (value-p["center_count"])*360/p["counts_per_turn"])
            c, s = np.cos(np.deg2rad(deg)), np.sin(np.deg2rad(deg))
            pos = pos + rot@shift
            rot = rot@neutral@np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
            result["joint_xyz_mm"][name] = pos.tolist()
            result["angle_deg"][name] = deg
            if name == "wrist_roll":
                result["eye_mm"] = (pos+rot@EYE_MM).tolist()
                result["camera_to_base"] = (rot@OPTICS).tolist()
                # Approximate centers of the distal pads in each link's own frame.
                result["fixed_tip_mm"] = (pos+rot@[-7.9, -.218, -98.127]).tolist()
                # Distal inner corners visible to the camera, sampled from the
                # wrist_roll_follower and moving_jaw visual meshes in arm.xml.
                # Coordinates include geom transforms, in each link frame (mm).
                result["fixed_corner_mm"] = (pos+rot@[-8.161, 2.420, -102.581]).tolist()
        result["moving_tip_mm"] = (pos+rot@[-12.3, -74.727, 19.018]).tolist()
        result["moving_corner_mm"] = (pos+rot@[-12.027, -79.997, 16.148]).tolist()
        return result


def project(pose, point_mm):
    """Nominal pinhole projection. In-frame points can still be occluded."""
    offset = np.asarray(point_mm, dtype=float) - pose["eye_mm"]
    if offset.shape != (3,) or not np.isfinite(offset).all():
        raise ValueError("Need a finite point in the base frame")
    x, y, z = np.asarray(pose["camera_to_base"]).T @ offset
    angle = np.degrees(np.arctan2(np.hypot(x, y), z))
    if z <= 0:
        return dict(in_frame=False, pixel=None, off_axis_deg=float(angle))
    uv = CENTER + FOCAL * np.array([x, y]) / z
    inside = 0 <= uv[0] < WIDTH and 0 <= uv[1] < HEIGHT
    return dict(in_frame=bool(inside), pixel=uv.tolist(), off_axis_deg=float(angle))


def ray(pose, u, v):
    if not (0 <= u < WIDTH and 0 <= v < HEIGHT):
        raise ValueError("Pixel outside frame")
    vec = np.array(pose["camera_to_base"]) @ np.r_[[u, v]-CENTER, FOCAL]
    return np.array(pose["eye_mm"]), vec/np.linalg.norm(vec)


def triangulate(rays):
    """Reject stationary, nearly parallel, behind-camera or inconsistent bearings."""
    if len(rays) < 2:
        return None
    origins, directions = map(np.array, zip(*rays))
    if np.max(np.linalg.norm(origins-origins[0], axis=1)) < 10:
        return None
    planes = np.eye(3)-directions[:, :, None]*directions[:, None, :]
    system = planes.sum(axis=0)
    if np.linalg.cond(system) > 500:
        return None
    point = np.linalg.solve(system, np.einsum('ijk,ik->j', planes, origins))
    offsets = point-origins
    depths = (offsets*directions).sum(axis=1)
    errors = np.linalg.norm(offsets-directions*depths[:, None], axis=1)
    if np.any(depths <= 0) or np.max(errors) > 5 or np.max(FOCAL*errors/depths) > 5:
        return None
    return point.tolist()


class Scene:
    """Each session starts empty. Astra supplies consistent labels for fixed features."""

    def __init__(self, arm):
        self.arm = arm
        self.model = ArmGeometry(arm)
        self.frame = None
        self.seq = 0
        self.features = {}
        self.current_pose = None

    def track(self, sample):
        """Refresh arm geometry from validated feedback, never the requested targets."""
        self.current_pose = None
        measured = {n: sample[n]["position_counts"] for n in so101.JOINTS}
        timestamps = [sample[n]["received_ns"] for n in so101.JOINTS]
        self.current_pose = dict(self.model.pose(measured),
                                 sample_window_ns=[min(timestamps), max(timestamps)])

    def observe(self, stream, image):
        self.frame = self.current_pose = None
        if image.exists():
            raise ValueError("Refusing existing image")
        before = [so101_observe.collect(stream, self.arm) for _ in range(3)]
        start = time.monotonic_ns()
        subprocess.run(["rpicam-still", "-n", "-t", "900", "--rotation", "180",
                        "--width", str(WIDTH), "--height", str(HEIGHT), "--ev", "-1",
                        "-o", str(image)], check=True, timeout=6, stderr=subprocess.PIPE)
        end = time.monotonic_ns()
        after = [so101_observe.collect(stream, self.arm) for _ in range(3)]
        state = so101_observe.summarize(self.arm, before+after)
        pose = state["measured_counts"]
        if (state["issues"] or any(row[n]["position_counts"] != pose[n]
                                   for row in before+after for n in pose)
                or not image.is_file() or not image.stat().st_size):
            raise ValueError("Invalid or changing pose during exposure window")
        self.track(after[-1])
        self.seq += 1
        self.frame = dict(self.current_pose, seq=self.seq, arm_id=self.arm["arm_id"],
                          frame="upright_base_mm", calibrated=False, motion_permitted=False,
                          image=str(image), size_px=[WIDTH, HEIGHT], camera_window_ns=[start, end],
                          clock="Pi monotonic", goals=state["goals"])
        self.frame["projection"] = dict(
            base=project(self.frame, [0, 0, 0]),
            fixed=project(self.frame, self.frame["fixed_corner_mm"]),
            moving=project(self.frame, self.frame["moving_corner_mm"]))
        return self.frame

    def check_jaws(self, seq, fixed, moving):
        """Compare labeled corners on this frame only. Never fit a calibration from one pair."""
        if not self.frame or seq != self.seq:
            raise ValueError("Need the latest frame")
        errors = {}
        for name, point in (("fixed", fixed), ("moving", moving)):
            if (not isinstance(point, list) or len(point) != 2
                    or any(type(v) not in (int, float) for v in point)
                    or not (0 <= point[0] < WIDTH and 0 <= point[1] < HEIGHT)):
                raise ValueError("Expected a visible corner pixel [u,v]")
            expected = self.frame["projection"][name]
            if not expected["in_frame"]:
                raise ValueError(f"{name} corner outside modeled view")
            errors[name] = (np.array(point)-expected["pixel"]).tolist()
        return dict(seq=seq, observed_minus_model_px=errors,
                    gap_error_px=errors["moving"][0]-errors["fixed"][0],
                    calibrated=False, motion_permitted=False)

    def mark(self, seq, name, u, v):
        if not self.frame or seq != self.seq or not isinstance(name, str) or not name.strip():
            raise ValueError("Need a label on the latest frame")
        obs = ray(self.frame, u, v)
        history = self.features.setdefault(name, {})
        history[seq] = obs
        return dict(name=name, seq=seq, direction=obs[1].tolist(), eye_mm=obs[0].tolist(),
                    estimated_xyz_mm=triangulate(list(history.values())), views=len(history))


def main():
    import sys
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    args = parser.parse_args()
    scene = Scene(so101.reference())
    root = Path.home()/".local/state/northstar"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="scene-", dir=root))
    for line in sys.stdin:
        try:
            msg = json.loads(line)
            if msg == {"op": "observe"}:
                with so101_pi_read.open_adapter(args.port) as stream:
                    result = scene.observe(stream, folder/f"live-{time.monotonic_ns()}.jpg")
            elif isinstance(msg, dict) and msg.get("op") == "mark":
                result = scene.mark(msg["seq"], msg["name"], msg["u"], msg["v"])
            elif isinstance(msg, dict) and msg.get("op") == "check_jaws":
                result = scene.check_jaws(msg["seq"], msg["fixed"], msg["moving"])
            else:
                raise ValueError("Expected observe or mark")
        except (ValueError, TypeError, KeyError) as exc:
            result = {"error": str(exc)}
        print(json.dumps(result, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
