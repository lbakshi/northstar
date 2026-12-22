"""Paired simulation of joint calibration and independent link-angle prediction."""

import numpy as np

from .calibration import STARTS, STUDY_SEED, TOLERANCE_DEG, _score, _vary_dynamics
from .gravity_fit import (GravityFit, JOINTS, MOVING_READS, REST_READS, STEPS_PER_READ,
                          TICK_DEG, passive_copy)
from .profile import CENTER, DIRECTION, ZERO_DEG
from .timing import sample_motion
from .transmission import FLEX_DEG_PER_NM, NAMES, Transmission


# Each new start is checked from opposite sides of the gap. Neither is used to fit.
CHECKS = np.array([[45, -40, -22, 5, 0, 20], [-45, 5, -58, -10, 0, 20]])
CHECK_COUNTS = np.rint(CENTER + (CHECKS - ZERO_DEG) / (TICK_DEG * DIRECTION)).astype(int)
N = len(STARTS)
LAG_MS = 4.
JITTER_MS = 2.


def _draw(varied, bench, rng):
    # Preserve the draw order from calibration_study through the last noise sample.
    zero = ZERO_DEG.copy()
    zero[JOINTS] += rng.uniform(-1., 1., 2)
    phase = rng.uniform(-.5, .5, STARTS.shape)
    _vary_dynamics(varied, bench, rng.uniform(-.05, .05, 2), rng.uniform(-.1, .1, 2),
                   rng.uniform(0, 2 * np.pi))
    noise = rng.integers(-2, 3, (N, REST_READS + MOVING_READS, 6))
    checks = CHECK_COUNTS + rng.uniform(-.5, .5, CHECK_COUNTS.shape)
    starts = np.vstack((STARTS + phase, checks, checks))
    initial = zero + (starts - CENTER) * TICK_DEG * DIRECTION
    sides = np.ones((len(CHECKS), 2), dtype=int)
    flanks = np.vstack((rng.choice([-1, 1], (N, 2)), sides, -sides))
    check_noise = rng.integers(-2, 3, (2 * len(CHECKS), MOVING_READS, 6))
    delays = LAG_MS + rng.uniform(-JITTER_MS, JITTER_MS, (len(starts), MOVING_READS))
    return zero, initial, flanks, noise, check_noise, delays


def _observations(motors, zero, delays, noise, check_noise):
    """Delay motor samples before quantization. Resting readings precede release."""
    def counts(angles):
        return np.rint(CENTER + (angles - zero) / (TICK_DEG * DIRECTION)).astype(int)

    moving = counts(sample_motion(motors, delays))
    rest = np.repeat(counts(motors[:N, :1]), REST_READS, axis=1)
    histories = np.concatenate((rest, moving[:N]), axis=1) + noise
    return histories, moving[N:] + check_noise


def _conditions(mechanics, delays):
    on_time = np.zeros_like(delays)
    if mechanics == "baseline":
        yield "baseline", on_time
        yield "delay_1ms", np.full_like(delays, 1.)
        yield "delay_4ms", np.full_like(delays, LAG_MS)
        yield "timing", delays
    elif mechanics == "backlash_flex":
        yield "backlash_flex", on_time
        yield "combined", delays
    else:
        yield mechanics, on_time


def robustness_study(bench, trials=100, seed=STUDY_SEED):
    """Score the unmodified fit on paired arms. Keep scoring truth outside the fit."""
    if type(trials) is not int or not 1 <= trials <= 500:
        raise ValueError("trials must be an integer from 1 to 500")
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    estimator = GravityFit(bench)
    varied = passive_copy(bench)
    variants = {
        "baseline": Transmission(bench),
        "backlash": Transmission(bench, backlash=True),
        "flex": Transmission(bench, flex=True),
        "backlash_flex": Transmission(bench, backlash=True, flex=True),
    }
    truth, estimates, link_errors, peaks = [], {}, {}, {}
    for child in np.random.SeedSequence(seed).spawn(trials):
        zero, initial, flanks, noise, check_noise, delays = _draw(
            varied, bench, np.random.default_rng(child))
        truth.append(zero[JOINTS] - ZERO_DEG[JOINTS])
        for mechanics, simulator in variants.items():
            motors, links, deflections = simulator.simulate(varied, initial, zero, flanks)
            for joint, peak in deflections.items():
                summary = peaks.setdefault(mechanics, {})
                summary[joint] = np.maximum(summary.get(joint, 0.), peak).tolist()
            for name, lag in _conditions(mechanics, delays):
                histories, checks = _observations(motors, zero, lag, noise, check_noise)
                correction = estimator.estimate(histories)["fitted_mass_deg"]
                estimates.setdefault(name, []).append(correction)
                # Compare delayed readings with the current link at the nominal time.
                predicted = ZERO_DEG + (checks - CENTER) * TICK_DEG * DIRECTION
                actual = links[N:, STEPS_PER_READ::STEPS_PER_READ, JOINTS]
                errors = predicted[:, :, JOINTS] + correction - actual
                link_errors.setdefault(name, []).append(errors.reshape(-1, 2))

    scores = {}
    for name, corrections in estimates.items():
        errors = np.vstack(link_errors[name])
        scores[name] = {
            "zero_offsets": _score(np.asarray(truth), np.stack(corrections)),
            "held_out_link_angles": _score(np.zeros_like(errors), errors),
        }
    return {
        "simulation": True, "seed": seed, "trials_per_condition": trials,
        "estimated_joints": list(NAMES), "criterion_both_abs_deg": TOLERANCE_DEG,
        "estimator": "fitted_mass_and_dynamics",
        "observation": "Only integer motor counts. Fit assumes the nominal 10 ms cadence.",
        "assumptions": {
            "baseline": "Paired with calibration varied_dynamics, including ±2 ticks of noise.",
            "starts_per_trial": N, "stationary_reads": REST_READS, "moving_reads": MOVING_READS,
            "held_out_start_counts": CHECK_COUNTS.tolist(), "held_out_flank_pairs": [[1, 1], [-1, -1]],
            "link_scoring": "All held-out moving samples at nominal times. Samples are correlated.",
            "backlash_half_range_deg": np.degrees(variants["backlash"].model.joint(
                NAMES[0] + "_play").range[1]),
            "initial_play": "Random flank per joint and release for fitting. Soft stops can overshoot.",
            "flex_deg_per_Nm": FLEX_DEG_PER_NM, "spring_preload": "Static gravity equilibrium.",
            "timing_mean_delay_ms": LAG_MS, "timing_uniform_jitter_half_range_ms": JITTER_MS,
            "scope": "Synthetic transmission and timing. No physical measurements of these effects.",
        },
        "peak_relative_angles_deg": peaks, "scores": scores,
    }
