"""Read-only, per-step evidence for the simulation-only SO-101 session."""

import math


def _warning_counts(data):
    return tuple(item.number for item in data.warning)


def execute(arm, command):
    """Return the ordinary reply and a trajectory summary for one command."""
    data = arm.data
    before_time = float(data.time)
    before_warnings = _warning_counts(data)
    contacts = set()
    warnings = []
    phases = {"ramp": 0, "settling": 0, "endpoint": 0, "reset": 0, "observe": 0}
    minimum = math.inf
    last_time = before_time
    interrupted = False

    def sample(phase):
        nonlocal minimum, last_time, interrupted
        phases[phase] += 1
        now = float(data.time)
        if phase in ("ramp", "settling") and now <= last_time:
            interrupted = True
        last_time = now
        minimum = min(minimum, float(data.site("gripperframe").xpos[2]) * 1000)
        for contact in data.contact:
            pair = tuple(sorted(arm.model.body(arm.model.geom_bodyid[g]).name for g in contact.geom))
            contacts.add(pair)
        for index, (old, new) in enumerate(zip(before_warnings, _warning_counts(data), strict=True)):
            if new > old and index not in warnings:
                warnings.append(index)

    # Reset discards the old state, so its trace starts with the new state.
    if not (isinstance(command, dict) and command.get("op") == "reset"):
        sample("observe")
    try:
        reply = arm.command(command, observer=sample)
    except (ValueError, OverflowError, RecursionError) as exc:
        reply = {"ok": False, "simulation": True, "error": str(exc)}
    if not sum(phases.values()) or last_time != float(data.time):
        sample("endpoint")
    steps = phases["ramp"] + phases["settling"]
    moving = isinstance(command, dict) and command.get("op") in ("move", "nudge") and reply["ok"]
    coverage = (steps > 0 and phases["ramp"] > 0 and phases["settling"] > 0 and phases["endpoint"] == 1) if moving else steps == 0
    if moving and float(data.time) <= before_time:
        interrupted = True
    if moving and not math.isclose(float(data.time) - before_time,
                                   steps * arm.model.opt.timestep, rel_tol=0, abs_tol=1e-8):
        interrupted = True
    if isinstance(command, dict) and command.get("op") == "reset" and reply["ok"]:
        if float(data.time) != 0:
            interrupted = True
    elif float(data.time) < before_time:
        interrupted = True
    trace = {
        "steps": steps,
        "min_z_mm": minimum,
        "contacts": [list(pair) for pair in sorted(contacts)],
        "warnings": warnings,
        "verified": bool(coverage and not interrupted and not warnings),
        "phases": phases,
        "start_time_s": before_time,
        "end_time_s": float(data.time),
        "last_sample_time_s": last_time,
    }
    return reply, trace
