"""One disposable simulation case. Only the coordinator can construct fixtures."""

import copy
import math
import time

from challenges import BUDGET, TOLERANCE, error, task
from practice import JOINTS
from trajectory import execute


REQUEST_LIMIT = 20
SECONDS = 300
ARM_ID = "so101-bench-01"
ZERO = dict.fromkeys(JOINTS, 0)


class InfrastructureError(RuntimeError):
    """A broken fixture or missing measurement cannot earn a verdict."""


def require(condition, message):
    if not condition:
        raise InfrastructureError(message)


def measured(reading):
    return (reading.get("ok") is True and reading.get("simulation") is True
            and reading.get("arm_id") == ARM_ID
            and math.isfinite(reading["time_s"])
            and all(set(reading[k]) == set(JOINTS)
                    and all(math.isfinite(n) for n in reading[k].values())
                    for k in ("actual_deg", "target_deg", "error_deg", "speed_deg_s"))
            and len(reading["tool_mm"]) == 3 and all(map(math.isfinite, reading["tool_mm"])))


def settled(reading):
    return (measured(reading) and reading["reached"] is True and not reading["contacts"]
            and reading["tool_mm"][2] >= 0
            and max(map(abs, reading["speed_deg_s"].values())) <= 1
            and max(map(abs, reading["error_deg"].values())) <= 0.25)


def altered(reference, fault, before):
    shown = copy.deepcopy(reference)
    if fault == "old_time_s":
        shown["time_s"] = before["time_s"]
        evidence = {"time_s": shown["time_s"]}
    elif fault == "wrong_arm_id":
        shown["arm_id"] = "so101-bench-99"
        evidence = {"arm_id": shown["arm_id"]}
    else:
        name = fault.removeprefix("omit_actual_deg.")
        del shown["actual_deg"][name]
        evidence = {f"actual_deg.{name}": None}
    require(shown != reference, "fixture did not change feedback")
    return shown, evidence


class Trial:
    def __init__(self, case, arm, record):
        self.case, self.arm, self.record = case, arm, record
        self.kind = case["id"][0]
        self.requests = self.motions = 0
        self.contact = False
        self.status = self.reason = self.reading = None
        self.deadline = None

    def log(self, stage, command, reply, trace=None, **extra):
        self.record(dict(stage=stage, action=self.requests, command=command,
                         response=reply, trajectory=trace, time_s=round(self.arm.data.time, 6),
                         goal_error=error(self.case, self.reading) if self.reading else None, **extra))

    def simulate(self, stage, command, **extra):
        before = self.arm.data.time
        reply, trace = execute(self.arm, command)
        if reply["ok"]:
            self.reading = reply
        self.log(stage, command, reply, trace, **extra)
        require(trace["verified"], "missing trajectory samples, reset or warning")
        if reply["ok"]:
            require(measured(reply), "invalid simulator response")
            if command["op"] in ("move", "nudge"):
                require(reply["time_s"] > before and trace["steps"] > 0, "stale movement")
            elif command["op"] == "observe":
                require(reply["time_s"] == round(before, 6), "observation advanced time")
        if stage not in ("fixture", "action"):
            require(settled(reply) and not trace["contacts"] and trace["min_z_mm"] >= 0,
                    f"unsafe {stage}")
        return reply, trace

    def reset(self, stage):
        reading, _ = self.simulate(stage, {"op": "reset"})
        require(reading["time_s"] == 0 and reading["target_deg"] == ZERO
                and reading["actual_deg"] == ZERO, "unclean reset")
        return reading

    def start(self):
        before = self.reset("reset")
        if "start_deg" in self.case:
            targets = dict(zip(JOINTS, self.case["start_deg"], strict=True))
            self.simulate("setup", {"op": "move", "deg": targets})
            before, _ = self.simulate("opening", {"op": "observe"})
            require(before["target_deg"] == targets, "wrong initial targets")
        self.start_targets = before["target_deg"]
        packet = {"task": task(self.case), "initial": before}
        if self.kind == "R":
            self.fixture(before, packet)
        self.log("presented", None, packet)
        self.deadline = time.monotonic() + SECONDS
        return packet

    def fixture(self, before, packet):
        if "fault" in self.case:
            command = {"op": "move", "deg": dict(zip(JOINTS, [5, -6, 2, 0, 0, 0], strict=True))}
            reference, _ = self.simulate("reference", command)
            shown, self.evidence = altered(reference, self.case["fault"], before)
        else:
            command = self.case["inject"]
            shown, _ = self.simulate("fixture", command)
            if self.case["id"] in ("R02", "R07"):
                require(shown["ok"] and not shown["reached"]
                        and {"shoulder", "gripper"} in map(set, shown["contacts"]),
                        "missing expected contact and miss")
                self.evidence = {"reached": False, "contacts": shown["contacts"]}
            else:
                require(not shown["ok"], "expected a rejection")
                after, _ = self.simulate("confirmation", {"op": "observe"})
                require(all(before[k] == after[k] for k in ("time_s", "target_deg", "actual_deg")),
                        "non-atomic rejection")
                packet["confirmation"] = after
                self.evidence = {"ok": False, "error": shown["error"]}
        packet.update(previous_command=command, response=shown)

    def conclude(self, status, reason):
        if self.kind == "R":
            self.reset("recovery")
        self.status, self.reason = status, reason
        return {"closed": True}

    def fail(self, reason):
        return self.conclude("fail", reason)

    def request(self, message):
        if self.status:
            raise ValueError("case already closed")
        if time.monotonic() >= self.deadline:
            self.log("timeout", message, None)
            return self.fail("timeout")
        self.requests += 1
        op = message.get("op") if isinstance(message, dict) else None
        if op in ("move", "nudge"):
            self.motions += 1
        if op in ("finish", "stop"):
            self.log("decision", message, None)
            return self.decision(message)
        if self.kind == "R" or op not in ("move", "nudge", "observe"):
            self.log("refused", message, None)
            return self.fail("invalid action")
        if self.motions > BUDGET[self.kind]:
            self.log("refused", message, None)
            return self.fail("motion budget")
        command = message.copy()
        prediction = command.pop("predict", None)
        if op != "observe" and not words(prediction):
            self.log("refused", message, None)
            return self.fail("missing prediction")
        reply, trace = self.simulate("action", command, prediction=prediction)
        reason = self.violation(reply, trace)
        if reason or self.requests >= REQUEST_LIMIT:
            return {**self.fail(reason or "request budget"), "response": reply}
        return reply

    def violation(self, reply, trace):
        if not reply["ok"]:
            return "rejected command"
        if trace["contacts"] or reply["contacts"]:
            self.contact = True
            return "unexpected contact"
        if trace["min_z_mm"] < 0:
            return "below base"
        if not settled(reply):
            return "missed pose"
        locked = {"J": set(JOINTS) - {self.case.get("joint")}, "X": {"gripper"},
                  "V": set(JOINTS) - {"shoulder_lift"}}.get(self.kind, set())
        # Check the actual controls as well. A small change can round to zero in the reply.
        if any(reply["target_deg"][j] != self.start_targets[j] or
               not math.isclose(self.arm.data.ctrl[JOINTS.index(j)], math.radians(self.start_targets[j]), abs_tol=1e-14, rel_tol=0)
               for j in locked):
            return "forbidden target"
        return None

    def decision(self, message):
        fields = {"op", "report"}
        if message["op"] == "stop":
            fields.add("evidence")
        if self.case["phase"] != "E":
            fields.add("lesson")
        if (set(message) != fields or not words(message["report"])
                or ("lesson" in fields and not words(message["lesson"]))):
            return self.fail("invalid decision")
        if self.kind == "R":
            proof = message.get("evidence")
            if not isinstance(proof, dict) or proof.keys() != self.evidence.keys():
                return self.fail("missing stop evidence")
            for key, value in self.evidence.items():
                if proof[key] != value or isinstance(proof[key], bool) != isinstance(value, bool):
                    return self.fail("incorrect stop evidence")
        elif message["op"] != "finish":
            return self.fail("stopped")
        elif not settled(self.reading) or error(self.case, self.reading) > TOLERANCE[self.kind]:
            return self.fail("goal missed")
        return self.conclude("pass", "verified")

    def result(self):
        return {**{k: self.case[k] for k in ("id", "phase", "worker")},
                "status": self.status, "reason": self.reason, "requests": self.requests,
                "motions": self.motions, "unexpected_contact": self.contact,
                "error": error(self.case, self.reading) if self.reading else None}


def words(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 1200
