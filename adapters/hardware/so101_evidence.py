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

MOTION_REASONS = {
    "settled": "The requested endpoint settled in the recorded feedback",
    "stop-tested": "The recorded stop test reached its measured endpoint",
    "cancelled": "The operator cancelled the movement",
    "preflight": "The initial state failed validation",
    "feedback": "Feedback was missing or invalid",
    "tracking": "The measured joint did not track the bounded request",
    "timeout": "The movement exceeded its time limit",
    "transport": "The motor exchange failed",
    "release": "Torque release was not confirmed",
    "internal": "The session ended with an internal error",
}


def _motion(observation):
    """Allow only typed facts into paired public lessons, never raw event text."""
    if observation.get("simulation") is not False or observation.get("kind") != "physical-motion":
        raise ValueError("Expected a physical movement capture")
    joint = observation.get("joint")
    action = observation.get("action")
    outcome = observation.get("outcome")
    release = observation.get("release")
    reason = observation.get("reason")
    displacement = observation.get("displacement_counts")
    speed = observation.get("peak_speed_raw")
    if (type(joint) is not str or type(action) is not str
            or type(outcome) is not str or type(release) is not str
            or type(reason) is not str
            or joint not in ("gripper", "wrist_roll")
            or action not in ("stop-test", "step", "return")
            or outcome not in ("complete", "stopped", "failed")
            or release not in ("verified-off", "unconfirmed", "untouched")
            or reason not in MOTION_REASONS
            or type(observation.get("issues")) is not list
            or any(type(item) is not str for item in observation["issues"])
            or type(observation.get("trace")) is not list
            or any(type(item) is not dict for item in observation["trace"])
            or (displacement is not None and (type(displacement) is not int
                                              or abs(displacement) > 65534))
            or (speed is not None and (type(speed) is not int or not 0 <= speed <= 32767))):
        raise ValueError("Invalid movement capture")
    if outcome == "complete" and (release != "verified-off" or observation["issues"]
            or displacement is None or speed is None or not observation["trace"]
            or reason != ("stop-tested" if action == "stop-test" else "settled")):
        raise ValueError("Unverified movement completion")
    if outcome == "stopped" and reason != "cancelled":
        raise ValueError("Stopped movement requires operator cancellation")
    if outcome == "failed" and reason in ("settled", "stop-tested", "cancelled"):
        raise ValueError("Failed movement requires a failure reason")
    if outcome != "complete" and not observation["issues"]:
        raise ValueError("Stopped movement requires a local issue")
    evidence = (f"Requested {action} on {joint}. "
                f"{MOTION_REASONS[reason]}. ")
    if "startup" in observation:
        if observation["startup"] != "measured-gripper" or joint != "gripper":
            raise ValueError("Invalid movement startup type")
        evidence = "Measured gripper startup requested. " + evidence
    if displacement is not None:
        evidence += f"Observed net encoder displacement was {displacement:+d} counts. "
    if speed is not None:
        evidence += f"Peak reported raw speed magnitude was {speed}. "
    evidence += ("Final torque-off feedback was recorded."
                 if release == "verified-off" else
                 "Final torque-off state was not confirmed.")
    lesson = ("The bounded movement completed with recorded endpoint and torque-off feedback."
              if outcome == "complete" else
              "The interrupted movement does not establish a completed or controlled stop.")
    next_check = ("Review the recorded stop behavior under independent support before another powered trial."
                  if action == "stop-test" else
                  "Review the local feedback and mechanical support before another powered trial.")
    return dict(kind="motion", outcome=outcome, evidence=evidence, lesson=lesson,
                next_check=next_check)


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
            if detail == "position_counts changed with unset goal":
                return f"{name} position changed while its goal was unset"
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
    if observation.get("kind") == "physical-motion":
        return _motion(observation)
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
        unset = pose["review"].get("unset_goals", [])
        evidence = f"{count}/18 addressed motor readings across three sequential sweeps."
        if gaps:
            evidence += " Goal gaps in encoder counts were " + ", ".join(gaps) + "."
        elif not unset:
            evidence += " All six goals matched their measured medians."
        if unset:
            evidence += (" Stored goals were unset for " + ", ".join(unset)
                         + ". Tracking gaps are unavailable for these joints.")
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
        if unset:
            lesson = "The read identified unset goals. These cannot establish tracking or authorize motion."
            next_check = "Review unset goals and any differences under independent support before further work."
        return dict(outcome="complete", evidence=evidence, lesson=lesson, next_check=next_check)
    reason = _reason(observation.get("issues"))
    return dict(
        outcome="stopped",
        evidence=f"{count}/18 addressed motor readings obtained. {reason}.",
        lesson="The stopped read cannot establish a complete six-joint state.",
        next_check="Investigate the stopped read before any separately approved hardware work.",
    )
