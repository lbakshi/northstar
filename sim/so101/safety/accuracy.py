"""Offline comparison only. Test each play assumption on every simulated plant."""

from itertools import product
from math import copysign, degrees

import mujoco as mj
import numpy as np

from ..practice import JOINTS
from ..twin.profile import PROFILE, TICKS, bench_model, model_angles_deg
from .bench import Bench, SEED, TICK_MS
from .controller import QUIET, SUPPORTED, TOL, WINDOW
from .plant import CONDITIONS
from .rehearsal import OBSERVE, leg, reversal

LOAD_JOINTS = ("shoulder_lift", "elbow_flex")
HALF_PLAY_DEG = (0., .5)
# Midpoint of the study range [0, 0.5]. The true compliance is never supplied.
COMPLIANCE_DEG_PER_NM = .25


def alignment_goals(reference, counts, half_play_deg):
    """Estimate two motor goals from a rigid model, encoders and a declared gap."""
    if type(half_play_deg) not in (int, float) or half_play_deg not in HALF_PLAY_DEG:
        raise ValueError("A study play assumption is required")
    pose = model_angles_deg(reference, counts)
    data = mj.MjData(reference)
    data.qpos[:] = np.radians(pose)
    mj.mj_forward(reference, data)
    quantum = 360 / TICKS
    goals = {}
    for joint in LOAD_JOINTS:
        i = JOINTS.index(joint)
        # Bias torque opposes gravity. Assume a settled, gravity-loaded flank.
        torque = data.qfrc_bias[i]
        if not np.isfinite(torque) or torque == 0:
            raise ValueError("Unknown load direction")
        servo = degrees(torque / reference.actuator_gainprm[i, 0])
        trim = servo + torque * COMPLIANCE_DEG_PER_NM + copysign(half_play_deg, torque)
        goals[joint] = float(pose[i]) + quantum * round(trim / quantum)
    return goals


def adjusted_pair(b, reference, half_play_deg, joint, sign, link_targets):
    """Two supervised setup steps, then the unchanged measured reversal."""
    result = dict(half_play_deg=half_play_deg, setup=[], setup_passed=False, pair=None, passed=False,
                  hazards_ms=b.hazards)
    start = b.command(OBSERVE)
    if start["state"] != "ready":
        return dict(result, error=start["reason"] or start["state"])
    goals = alignment_goals(reference, start["frame"]["counts"], half_play_deg)
    for name, goal in goals.items():
        obs = b.command(OBSERVE)
        delta = goal - obs["angles_deg"][JOINTS.index(name)]
        step = leg(b, name, delta, "align-" + name, by_joint=True, link_target=start["angles_deg"])
        result["setup"].append(step)
        if not step["measured"]:
            return result

    # Save setup hazards separately so a later failure cannot change this verdict.
    setup_hazards = bool(b.hazards)
    # Only the supervisor can stop the script. Evaluate all plant evidence offline.
    pair = reversal(b, joint, sign, by_joint=True, link_targets=link_targets)
    result["pair"] = pair
    first, last = (step["plant"] for step in result["setup"])
    # After the first step the elbow has yet to be adjusted. Preserve its full
    # six-axis score above and require all six in tolerance after the second.
    result["setup_passed"] = (not setup_hazards and first["unintended_deg"] <= TOL
                              and first["final_peak_deg_s"] <= QUIET
                              and first["joint_error_deg"][LOAD_JOINTS[0]] <= TOL
                              and last["passed"])
    result["passed"] = result["setup_passed"] and pair["plant_passed"]
    return result


def comparison(reference, condition, joint, sign, flank, seed, histories, trace=None):
    def bench(name):
        label = f"{seed}-{condition}-{joint}-{sign}-{name}"
        b = Bench(label, condition, flank, seed, trace)
        b.record(case=label, condition=condition, flank=flank, seed=seed)
        return b

    original = bench("original")
    counts = []

    def collect(frame):
        counts.append(frame.counts)
        return frame

    if not original.start(True, collect):
        raise RuntimeError("Invalid control startup")
    history = histories.setdefault(tuple(counts), len(histories))
    start_links = original.truth["links_deg"]
    control = reversal(original, joint, sign, by_joint=True)
    if not control["measured"]:
        raise RuntimeError("Incomplete control pair has no common reference")
    targets = tuple(step["target_deg"] for step in control["legs"])
    missed = [name for name in JOINTS if any(
        step["plant"]["joint_error_deg"][name] > TOL for step in control["legs"])]
    trials = []
    for play in HALF_PLAY_DEG:
        b = bench(f"play-{play}")
        if not b.start(True):
            raise RuntimeError("Invalid comparison startup")
        trials.append(adjusted_pair(b, reference, play, joint, sign, targets))
    return dict(flank=flank, history_id=history, startup_frames=len(counts), startup_links_deg=start_links,
                control=control, hazards_ms=original.hazards, moving_miss=joint in missed,
                held_misses=[name for name in missed if name != joint], trials=trials)


def summary(rows):
    """Keep the two hypotheses separate. There is no automatic selector."""
    results = {}
    for condition in CONDITIONS:
        cases = [row for row in rows if row["control"]["condition"] == condition]
        trials = [trial for row in cases for trial in row["trials"]]
        results[condition] = dict(
            pairs=len(cases),
            original_passed=sum(row["control"]["plant_passed"] for row in cases),
            moving_only=sum(row["moving_miss"] and not row["held_misses"] for row in cases),
            held_only=sum(not row["moving_miss"] and bool(row["held_misses"]) for row in cases),
            both=sum(row["moving_miss"] and bool(row["held_misses"]) for row in cases),
            assumptions=[dict(half_play_deg=play,
                              passed=sum(t["passed"] for t in trials if t["half_play_deg"] == play))
                         for play in HALF_PLAY_DEG])
    return results


def accuracy(trace=None):
    """Pair original starts and an opposite-flank replication with new timing."""
    reference = bench_model()
    runs = []
    for seed, side in ((SEED, 1), (SEED + 1, -1)):
        histories = {}
        rows = [comparison(reference, condition, joint, sign, side * sign, seed, histories, trace)
                for condition, joint, sign in product(CONDITIONS, SUPPORTED, (-1, 1))]
        runs.append(dict(seed=seed, flank_relative_to_request=side, summary=summary(rows), cases=rows))
    return dict(simulation=True, decisions="scripted", arm_id=PROFILE["arm_id"], joint_order=JOINTS,
                profile=PROFILE["version"], mujoco=mj.__version__, numpy=np.__version__,
                tick_ms=TICK_MS, settle_ms=WINDOW, tolerance_deg=TOL,
                assumed_compliance_deg_per_nm=COMPLIANCE_DEG_PER_NM, runs=runs)
