"""Read snapshots and run independent, simulation-only bench experiments."""
import argparse
import json
from pathlib import Path

import mujoco as mj
import numpy as np

from ..practice import JOINTS
from .calibration import STUDY_SEED, calibration_study
from .profile import PROFILE, ZERO_DEG, audit_archive, bench_model, bounds_deg, estimate_pose
from .motion import compare_motion
from .heights import height_study
from .robustness import robustness_study
from .stops import compare_stops
from .uncertainty import uncertainty_study


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("profile", help="show saved calibration and assumed model alignment")
    audit = commands.add_parser("audit", help="check an archived calibration and hand sweep")
    audit.add_argument("directory", type=Path)
    pose = commands.add_parser("pose", help="estimate a pose from a recorded six-count snapshot")
    pose.add_argument("counts", type=int, nargs=6, metavar="COUNT")
    pose.add_argument("--original", action="store_true", help="apply the old hand-sweep conversion once")
    commands.add_parser("motion", help="compare paths for a fixed-tool wrist rotation")
    heights = commands.add_parser("heights", help="score encoder-only predictions across matched reaches")
    heights.add_argument("--seed", type=int, default=101, help="seed for the noise comparisons")
    calibration = commands.add_parser("calibration", help="estimate hidden shoulder and elbow zeros in simulation")
    calibration.add_argument("--seed", type=int, default=STUDY_SEED)
    calibration.add_argument("--trials", type=int, default=100)
    robustness = commands.add_parser("robustness", help="stress-test encoder calibration in simulation")
    robustness.add_argument("--seed", type=int, default=STUDY_SEED)
    robustness.add_argument("--trials", type=int, default=100)
    commands.add_parser("stops", help="compare simulated holds, power cuts and hypothetical catches")
    uncertainty = commands.add_parser("uncertainty", help="measure synthetic sensitivity")
    uncertainty.add_argument("--samples", type=int, default=2048)
    uncertainty.add_argument("--seed", type=int, default=101)
    args = parser.parse_args()
    model = bench_model()
    limits = bounds_deg(model)
    result = {
        "simulation": True, "physical_alignment_verified": False,
        "arm_id": PROFILE["arm_id"], "profile_id": PROFILE["version"],
        "mujoco": mj.__version__, "numpy": np.__version__,
        "model": model.names.split(b"\0", 1)[0].decode(),
        "timestep_s": model.opt.timestep, "joint_order": JOINTS,
        "frame": "base origin, +X neutral forward, +Y left, +Z up",
        "assumptions": PROFILE["assumptions"],
    }
    try:
        if args.action == "profile":
            payload = {"calibration": PROFILE, "effective_bounds_deg": limits.tolist()}
        elif args.action == "audit":
            payload = audit_archive(args.directory)
        elif args.action == "pose":
            payload = estimate_pose(model, args.counts, original=args.original)
        elif args.action == "motion":
            payload = compare_motion(model, limits)
        elif args.action == "heights":
            payload = height_study(model, args.seed)
        elif args.action == "calibration":
            payload = calibration_study(model, args.trials, args.seed)
        elif args.action == "robustness":
            payload = robustness_study(model, args.trials, args.seed)
        elif args.action == "stops":
            payload = compare_stops(model)
        elif args.action == "uncertainty":
            payload = uncertainty_study(model, limits, ZERO_DEG, args.samples, args.seed)
        result[args.action] = payload
        print(json.dumps(result, allow_nan=False, indent=2))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
