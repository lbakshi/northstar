"""Offline, historical-only diagnosis of one saved SO-101 Mac capture."""

import argparse
import json
import os
from pathlib import Path
import stat

from . import so101, so101_evidence


ISSUE_SUFFIX = " goal unset. Ordinary torque enable blocked"


def _regular_capture(path):
    """Reject links and special files before loading any capture bytes."""
    path = Path(path).absolute()
    for parent in (path, *path.parents):
        if stat.S_ISLNK(parent.lstat().st_mode):
            raise ValueError("Capture path includes a symbolic link")
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("Expected a regular capture file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    descriptor = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError("Expected a regular capture file")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            return json.load(stream, object_pairs_hook=so101.unique)
    finally:
        os.close(descriptor)


def _unset_rejection(capture, arm):
    if not capture["issues"] or "startup" in capture:
        return False
    issue = capture["issues"][0]
    if not issue.endswith(ISSUE_SUFFIX):
        return False
    name = issue[:-len(ISSUE_SUFFIX)]
    if (name not in so101.JOINTS or capture["reason"] != "preflight"
            or capture["outcome"] != "failed" or capture["release"] != "untouched"
            or capture.get("first_failure", "preflight") != "preflight"
            or len(capture["issues"]) != 1
            or any(event.get("phase") != "preflight" or "address" in event
                   or "value" in event for event in capture["trace"])):
        return False
    # The first rejected read terminates ordinary preflight.
    if capture["trace"] and capture["trace"][-1].get("joint") == name:
        row = capture["trace"][-1].get("reading")
        if (type(row) is dict and row.get("goal_counts") == 0
                and row.get("goal_time_raw") == 0 and row.get("torque") == 0):
            try:
                if not so101.inspect_joint(arm, name, row, allow_unset=True):
                    return True
            except (KeyError, TypeError, ValueError):
                pass
    return False


def diagnose(capture, arm):
    """Classify saved evidence only; never return private fields or counts."""
    result = dict(motion_permitted=False, historical_only=True,
                  captured_utc=None, status="incomplete_capture",
                  explanation="The saved capture is malformed or incomplete. Its startup cause is unconfirmed.")
    if type(capture) is not dict:
        return result
    try:
        so101.check_record(capture, arm)
        if capture.get("kind") == "physical-observation" and capture.get("simulation") is None:
            pose = so101.summarize(capture, arm)
            result["captured_utc"] = capture["captured_utc"]
            if pose["review"].get("unset_goals"):
                result.update(status="stationary_unset_only",
                              explanation="The stationary read found unset goals. The cause of a motion stop is unknown.")
            else:
                result.update(status="no_unset_evidence",
                              explanation="The stationary read does not show unset goals or a motion rejection.")
            return result
        if capture.get("kind") != "physical-motion":
            return result
        so101_evidence.describe(capture, arm)
        result["captured_utc"] = capture["captured_utc"]
        if _unset_rejection(capture, arm):
            result.update(status="confirmed_unset_rejection",
                          blocking_joint=capture["trace"][-1]["joint"],
                          explanation="Ordinary control rejected an unset goal before any recorded write.")
        elif capture["outcome"] == "complete":
            result.update(status="no_unset_evidence",
                          explanation="The saved movement completed and does not show an unset-goal preflight rejection.")
        elif capture["reason"] == "transport":
            result.update(status="other_failure",
                          explanation="The saved run shows a communication failure. The startup lock is unconfirmed.")
        else:
            result.update(status="other_failure",
                          explanation="The saved motion request does not confirm an unset-goal preflight rejection.")
    except (KeyError, TypeError, ValueError, OverflowError):
        pass
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("capture", type=Path, help="Saved capture JSON file")
    args = parser.parse_args(argv)
    try:
        capture = _regular_capture(args.capture)
        report = diagnose(capture, so101.reference())
    except (OSError, ValueError, TypeError, OverflowError, UnicodeError, RecursionError):
        report = dict(motion_permitted=False, historical_only=True, captured_utc=None,
                      status="incomplete_capture",
                      explanation="The saved capture cannot be read or validated. Its startup cause is unconfirmed.")
    print(json.dumps(report, allow_nan=False))
    return 0 if report["status"] != "incomplete_capture" else 2


if __name__ == "__main__":
    raise SystemExit(main())
