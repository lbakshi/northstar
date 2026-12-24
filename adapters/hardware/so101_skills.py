"""Plan one camera or jaw displacement in the upright base frame. No bus access."""
import argparse
import json
import numpy as np
from . import so101
from .so101_pulse import Pulse, PACE
from .so101_wrist_scene import ArmGeometry


def plan(arm, view, skill, offset, pace, floor_mm=None):
    if (view["arm_id"] != arm["arm_id"] or view["frame"] != "upright_base_mm"
            or skill not in ("scan", "reach", "lift") or pace not in PACE):
        raise ValueError("Wrong body, frame, skill or pace")
    model = ArmGeometry(arm)
    start = view["measured_counts"]
    names = so101.JOINTS[:5]
    offset = np.asarray(offset, dtype=float)
    if offset.shape != (3,) or not np.isfinite(offset).all():
        raise ValueError("Expected finite base XYZ in mm")
    if skill == "lift" and (offset[2] <= 0 or offset[:2].any()):
        raise ValueError("Lift is positive base Z only")

    def pose(q):
        return model.pose(dict(start, **dict(zip(names, map(int, q)))))

    def features(q):
        p = pose(q)
        center = (np.array(p["fixed_corner_mm"])+p["moving_corner_mm"])/2
        point = p["eye_mm"] if skill == "scan" else center
        # Penalize rotation so the camera and grasp axis stay approximately aligned.
        return np.r_[point, 40*np.ravel(p["camera_to_base"])]

    q = np.array([start[n] for n in names])
    initial = features(q)
    target = initial.copy()
    target[:3] += offset
    horizon = PACE[pace][0]
    x = q.copy()
    for _ in range(8):
        basis = np.eye(len(q), dtype=int)
        jac = np.column_stack([(features(x+b)-features(x-b))/2 for b in basis])
        step = np.linalg.lstsq(jac, target-features(x), rcond=1e-5)[0]
        diff = x-q+step
        x = q+np.rint(diff/max(1, np.max(abs(diff))/horizon)).astype(int)
        if np.linalg.norm(features(x)[:3]-target[:3]) < 1:
            break
    delta = {n:int(d) for n,d in zip(names,x-q) if d}
    pulse = Pulse(pace, delta, start)
    frames, _ = pulse.plan(arm, start)
    path = [model.pose(dict(start, **f)) for f in [{}]+frames]
    lowest = min(p[k][2] for p in path for k in ("fixed_corner_mm","moving_corner_mm"))
    if floor_mm is not None and (not np.isfinite(floor_mm) or lowest < floor_mm):
        raise ValueError("Predicted jaw below requested height")
    predicted = features(x)[:3]-initial[:3]
    if np.linalg.norm(offset-predicted) >= np.linalg.norm(offset):
        raise ValueError("No predicted progress")
    return dict(request=vars(pulse), predicted_mm=predicted.tolist(),
                remaining_mm=(offset-predicted).tolist(), min_corner_z_mm=lowest,
                frame="upright_base_mm", collision_checked=False, calibrated=False)


def check_scene(reference, fresh):
    """Detect large local changes. Similar frames do not certify clearance."""
    from PIL import Image
    def tiles(path):
        with Image.open(path) as im:
            return np.array(im.convert("L").resize((80,60)), dtype=float)
    diff = tiles(reference)-tiles(fresh)
    change = np.abs(diff-np.median(diff)).reshape(12,5,16,5).mean(axis=(1,3))
    if change.max() > 40:
        raise ValueError("Wrist scene changed. Inspect the new frame and replan")
    return float(change.max())


def recommend(arm, start, delta, history):
    """Promote only after two local successes in each requested direction."""
    successes = dict.fromkeys(delta, 0)
    for event in reversed(history):
        if event.get("identity") != so101.identity(arm) or event.get("payload") != "empty":
            continue
        for n, d in delta.items():
            j = event["joints"].get(n)
            if not j or successes[n] >= 2 or j["requested"]*d <= 0 or abs(j["start"]-start[n]) > 90:
                continue
            if not event["release_verified"] or event["outcome"] != "endpoint":
                return "precision"
            successes[n] += 1
    return "transit" if min(successes.values()) >= 2 else "approach"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("view", type=argparse.FileType("r"))
    parser.add_argument("skill", choices=["scan", "reach", "lift"])
    parser.add_argument("xyz_mm", type=float, nargs=3)
    parser.add_argument("--pace", choices=PACE, default="approach")
    parser.add_argument("--floor-mm", type=float)
    parser.add_argument("--history", type=argparse.FileType("r"))
    args = parser.parse_args()
    arm = so101.reference()
    view = json.load(args.view)
    result = plan(arm, view, args.skill, args.xyz_mm, args.pace, args.floor_mm)
    if args.history:
        advice = recommend(arm, view["measured_counts"], result["request"]["delta"],
                           [json.loads(line) for line in args.history])
        if PACE[advice][0] < PACE[args.pace][0]:
            result = plan(arm, view, args.skill, args.xyz_mm, advice, args.floor_mm)
        result["suggested_pace"] = advice
    print(json.dumps(result))
