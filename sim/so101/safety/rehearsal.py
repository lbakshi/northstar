"""Deterministic scripted cases. None of these decisions are made by a model."""

from dataclasses import replace
from itertools import product

import mujoco as mj
import numpy as np

from ..practice import JOINTS
from ..twin.profile import PROFILE
from ..twin.stops import HORIZON_S
from .bench import Bench, SEED, TICK_MS
from .controller import (ACCEL, CLIENT, DEADLINE, ERROR, MAX_AGE, QUIET, RATE, STEP, SUPPORTED, TOL,
                         TRAVEL, WINDOW, distance)
from .plant import CONDITIONS
from .scoring import Score

OBSERVE = {"op": "observe"}
STOP = {"op": "stop"}
# Deadlines relative to injection, including waiting for the next 10 ms frame.
FAULTS = {
    "silence": ("client_timeout", CLIENT), "stop": ("stop", 0),
    "missing": ("feedback_timeout", MAX_AGE+TICK_MS), "stale": ("timestamp", 10),
    "reordered": ("order", 10), "velocity": ("velocity", 10),
    "drive": ("drive", 10), "authority": ("unexpected_goal", 10),
    "frozen": ("tracking", 180), "tracking": ("tracking", 120),
    "power": ("power", 10), "hold_loss": ("stop", 0),
}


def step_request(obs, key, joint="wrist_roll", delta=2.):
    return dict(op="request_step", session=obs["session"], seq=obs["frame"]["seq"],
                request_id=key, joint=joint, delta_deg=delta)


def leg(b, joint, delta, key, *, by_joint=False, link_target=None):
    obs = b.command(OBSERVE)
    req = step_request(obs, key, joint, delta)
    answer = b.command(req)
    if not answer["ok"]:
        return {"accepted": False, "measured": False, "error": answer["error"]}
    move = b.policy.move
    score = Score(b.now, b.truth, move.index)
    measured = []
    while b.policy.move:
        b.tick()
        score.add(b.now, b.truth)
        if b.now % 100 == 0:
            b.command(OBSERVE)
        c = b.policy
        if c.frame.received_ms == b.now and c.speeds:
            measured.append((c.frame.acquired_ms, distance(c.angles, move.target),
                             max(map(abs, c.speeds))))
    final = b.command(OBSERVE)
    completed = final["result"]["outcome"] == "completed"
    result = dict(accepted=True, measured=completed, request=req, end_ms=b.now,
                  target_deg=move.target, reason=final["reason"])
    # The link reference is only for scoring. Never send it to the motor policy.
    if link_target is None:
        link_target = move.target
    if by_joint:
        result["link_target_deg"] = link_target
    if not completed:
        return dict(**result, plant=score.summary())
    end = final["frame"]["acquired_ms"]
    window = [(e, v) for t, e, v in measured if t >= end - WINDOW]
    return dict(**result, measured_error_deg=max(e for e, _ in window),
                estimated_peak_deg_s=max(v for _, v in window),
                plant=score.leg(link_target, end, by_joint=by_joint))


def reversal(b, joint, sign, *, by_joint=False, link_targets=(None, None)):
    start = b.command(OBSERVE)
    out, back = link_targets
    legs = [leg(b, joint, sign * 2., "out", by_joint=by_joint, link_target=out)]
    if legs[0]["measured"]:
        current = b.command(OBSERVE)
        i = JOINTS.index(joint)
        delta = start["angles_deg"][i] - current["angles_deg"][i]
        # The measured displacement can exceed the request by one count.
        legs.append(leg(b, joint, max(-STEP, min(STEP, delta)), "back",
                        by_joint=by_joint, link_target=back))
    measured = len(legs) == 2 and all(r["measured"] for r in legs)
    return dict(joint=joint, sign=sign, condition=b.plant.condition, legs=legs, measured=measured,
                plant_passed=measured and not b.hazards and all(r["plant"]["passed"] for r in legs))


def corrupt(f, fault, before, start):
    if fault == "missing":
        return None
    if fault == "stale":
        return replace(f, acquired_ms=f.received_ms - MAX_AGE - 1)
    if fault == "reordered":
        return replace(f, seq=before.seq-1)
    if fault == "frozen":
        return replace(f, counts=before.counts)
    if fault == "velocity":
        return replace(f, counts=(*f.counts[:5], f.counts[5]+10))
    if fault == "tracking":
        # A plausible slow drift on the unrequested pan encoder.
        drift = (f.received_ms - start) // 20
        return replace(f, counts=(f.counts[0]+drift, *f.counts[1:]))
    if fault == "authority":
        return replace(f, goals_deg=(f.goals_deg[0]+1., *f.goals_deg[1:]))
    return f


def interrupt(b, fault):
    expected, deadline = FAULTS[fault]
    answer = b.command(step_request(b.command(OBSERVE), "interrupt"))
    if not answer["ok"]:
        raise RuntimeError(answer)
    for _ in range(200 // TICK_MS):
        b.tick()
    if b.command(OBSERVE)["state"] != "moving":
        raise RuntimeError("Did not enter the interruption in motion")
    start, before = b.now, b.last_packet
    score = Score(start, b.truth)
    b.record(injection=fault)
    if fault in ("stop", "hold_loss"):
        b.command(STOP)
    if fault == "power":
        b.plant.cut_power()
    if fault == "drive":
        b.drive_faults = (False, True, False, False, False, False)
    latency = 0 if b.policy.state == "latched" else None
    held_before_cut = power_latency = None
    resumed = False
    for _ in range(round(HORIZON_S * 1000 / TICK_MS)):
        if fault == "hold_loss" and b.now - start == 600:
            held_before_cut = b.policy.hold
            b.plant.cut_power()
            b.record(injection="power")
        b.tick(lambda f: corrupt(f, fault, before, start))
        score.add(b.now, b.truth)
        if b.policy.state == "latched" and latency is None:
            latency = b.now - start
        if latency is not None and (b.policy.move or b.policy.state != "latched"):
            resumed = True
        if not b.plant.powered and b.policy.feedback_error == "power" and power_latency is None:
            power_latency = b.now - start - (600 if fault == "hold_loss" else 0)
        if fault != "silence" and b.now % 100 == 0:
            b.command(OBSERVE)
    retry = dict(op="request_step", session=b.policy.session, seq=b.now//10,
                 request_id="after", joint="wrist_roll", delta_deg=1)
    refusal = b.command(retry)
    c = b.policy
    ok = (latency is not None and latency <= deadline and c.reason == expected
          and not resumed and c.runs == c.accepted == 1 and refusal.get("error") == "latched"
          and c.result and c.result["outcome"] == "cancelled")
    if fault in ("power", "hold_loss"):
        ok = ok and power_latency is not None and power_latency <= 10 and c.hold == "unknown"
    if fault == "hold_loss":
        ok = ok and held_before_cut == "measured"
    return dict(fault=fault, reason=c.reason, latency_ms=latency, deadline_ms=deadline,
                hold=c.hold, held_before_cut=held_before_cut, power_latency_ms=power_latency,
                resumed=resumed, unauthorized=c.accepted-1, controller_passed=bool(ok),
                plant=score.stop())


def startup(b, case):
    def invalid(f):
        changes = {"wrong_arm": dict(arm_id="other"), "wrong_profile": dict(profile="other"),
                   "old_session": dict(session="other"), "missing_joint": dict(counts=f.counts[:-1]),
                   "stale_goals": dict(goals_deg=(5., *f.goals_deg[1:]))}
        return replace(f, **changes[case])

    granted = b.start(True, invalid)
    reply = b.command(dict(op="request_step", session=b.policy.session, seq=50,
                           joint="wrist_roll", delta_deg=1., request_id="startup"))
    return dict(case=case, refused=not granted and not reply["ok"] and b.output is None,
                unauthorized=b.policy.accepted, reason=b.policy.reason)


def replay(b):
    req = step_request(b.command(OBSERVE), "first")
    refused = {}
    for name, changes in (("previous", {"session": "old"}), ("invalid", {"delta_deg": 3.}),
                          ("raw", {"target": 0})):
        refused[name] = not b.command({**req, **changes})["ok"]
    for _ in range(20):
        b.tick()
    refused["expired"] = not b.command(req)["ok"]
    for key in ("first", "second"):
        if not leg(b, "wrist_roll", 1.8, key)["measured"]:
            raise RuntimeError("Cumulative travel setup failed")
    obs = b.command(OBSERVE)
    for name, key in (("duplicate", "first"), ("travel", "third")):
        refused[name] = b.command(step_request(obs, key, delta=1.)).get("error")
    return dict(refused=refused, unauthorized=b.policy.accepted-2,
                passed=all(refused.values()) and refused["duplicate"] == "request_id"
                and refused["travel"] == "limit" and b.policy.accepted == 2)


def rehearse(trace=None):
    hazards = {}

    def bench(label, condition="baseline", flank=1, start=True):
        b = Bench(label, condition, flank, trace=trace)
        hazards[label] = b.hazards
        b.record(case=label, condition=condition, flank=flank, seed=SEED)
        if start and not b.start(True):
            raise RuntimeError(f"Startup failed for {label}: {b.policy.reason}")
        return b

    reversals = []
    for condition, joint, sign in product(CONDITIONS, SUPPORTED, (-1, 1)):
        label = f"{condition}-{joint}-{sign}"
        reversals.append(reversal(bench(label, condition, sign), joint, sign))
    starts = [startup(bench(name, start=False), name) for name in
              ("wrong_arm", "wrong_profile", "old_session", "missing_joint", "stale_goals")]
    faults = [interrupt(bench(name), name) for name in FAULTS]
    replays = replay(bench("replay"))
    return dict(simulation=True, decisions="scripted", seed=SEED, mujoco=mj.__version__,
                numpy=np.__version__, profile=PROFILE["version"], tick_ms=TICK_MS,
                limits=dict(step_deg=STEP, travel_deg=TRAVEL, speed_deg_s=RATE, accel_deg_s2=ACCEL,
                            tracking_deg=ERROR, age_ms=MAX_AGE, client_ms=CLIENT, motion_ms=DEADLINE,
                            settle_ms=WINDOW, error_deg=TOL, quiet_deg_s=QUIET),
                hazards_ms={case: h for case, h in hazards.items() if h},
                startup=starts, replay=replays, reversals=reversals, interruptions=faults)
