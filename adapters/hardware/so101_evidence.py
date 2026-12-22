"""Conservative, shareable descriptions of a Northstar physical read."""

from . import so101


ISSUE_FIELDS = {
    "firmware": "firmware mismatch",
    "model_number": "motor model mismatch",
    "id": "motor ID mismatch",
    "baud_code": "bus setting mismatch",
    "settings_sha256": "saved configuration mismatch",
    "range_min": "saved limit mismatch",
    "range_max": "saved limit mismatch",
    "homing_offset": "saved offset mismatch",
    "operating_mode": "operating mode mismatch",
    "torque": "unexpected torque state",
    "locked": "unexpected configuration lock state",
    "fault": "motor fault reported",
    "pending_write": "pending write reported",
    "moving": "movement reported",
    "speed_raw": "nonzero speed reported",
    "position_counts": "position outside saved limits",
    "goal_counts": "goal outside saved limits",
    "goal_time_raw": "goal timing changed during read",
    "speed_setting_raw": "speed setting changed during read",
    "acceleration": "acceleration changed during read",
    "torque_limit_raw": "torque limit changed during read",
}


def _coverage(observation):
    samples = observation.get("samples")
    if not isinstance(samples, list) or len(samples) > so101.SAMPLES:
        raise ValueError("Invalid physical read coverage")
    count = 0
    for sample in samples:
        if not isinstance(sample, dict) or not set(sample).issubset(so101.JOINTS):
            raise ValueError("Invalid physical read coverage")
        count += len(sample)
    return count


def _reason(issues):
    if not isinstance(issues, list) or not issues or any(not isinstance(v, str) for v in issues):
        raise ValueError("Expected a stopped read with issues")
    # Never put exception text, a serial path or an arbitrary note into Git.
    for issue in issues:
        name, separator, detail = issue.partition(": ")
        if separator and name in so101.JOINTS:
            if detail == "operator interrupted the read":
                return f"The operator interrupted the read at {name}"
            if detail == "goal_counts changed during read":
                return f"{name} goal changed during read"
            if detail.startswith(("Incomplete servo", "Unexpected servo", "Servo packet", "Servo reported")):
                return f"{name} did not return a valid status packet"
            field = detail.split(":", 1)[0].split(" ", 1)[0]
            if field in ISSUE_FIELDS:
                return f"{name} reported a problem ({ISSUE_FIELDS[field]})"
    return "read or validation stopped"


def describe(observation, arm):
    """Return four lines for a ledger and playbook entry from a physical capture."""
    if not isinstance(observation, dict):
        raise ValueError("Expected a physical observation")
    so101.check_record(observation, arm)
    if observation.get("kind") != "physical-observation" or observation.get("simulation") is not None:
        raise ValueError("Expected a physical observation")
    count = _coverage(observation)
    if observation.get("issues") == []:
        pose = so101.summarize(observation, arm)
        gaps = [
            f"{name} {joint['goal_minus_median_counts']:+g}"
            for name, joint in pose["joints"].items()
            if joint["goal_minus_median_counts"]
        ]
        varied = [
            f"{name} {joint['spread_counts']} counts"
            for name, joint in pose["joints"].items()
            if joint["spread_counts"]
        ]
        evidence = f"{count}/18 addressed motor readings across three sequential sweeps."
        if gaps:
            evidence += " Goal gaps in encoder counts were " + ", ".join(gaps) + "."
        else:
            evidence += " All six goals matched their measured medians."
        if varied:
            evidence += " Position spread was " + ", ".join(varied) + "."
        else:
            evidence += " No position variation was observed in these samples."
        lesson = ("The read identified goal gaps or position variation that need investigation."
                  if gaps or varied else
                  "This short, sequential read found no goal gap or position variation.")
        next_check = ("Investigate the listed differences with independent support and fresh approval."
                      if gaps or varied else
                      "Compare another independently supported observation before drawing a conclusion.")
        return dict(outcome="complete", evidence=evidence, lesson=lesson, next_check=next_check)
    reason = _reason(observation.get("issues"))
    return dict(
        outcome="stopped",
        evidence=f"{count}/18 addressed motor readings obtained. {reason}.",
        lesson="The stopped read cannot establish a complete six-joint state.",
        next_check="Investigate the stopped read before any separately approved hardware work.",
    )
