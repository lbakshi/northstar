"""Coordinate three isolated local SO-101 simulations, with human-reviewed phase gates."""

import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import platform
import re
import secrets
import subprocess
import time

import mujoco
import numpy

from challenges import BUDGET, MANIFEST, TOLERANCE, load_manifest
from practice import Arm, JOINTS, MODEL, unique_keys
from report import render
from scoring import REQUEST_LIMIT, SECONDS, Trial, words
from worker import CHANNELS


HERE = Path(__file__).resolve().parent
RUNS = HERE / "Saved" / "runs"
BRIEF = HERE / "brief.md"
PHASES = ("P1", "P2", "E")
WORKERS = "ABC"
ASTRA = "gpt-6.3-astra"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n"


def save(path, text):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(text)
    temp.replace(path)


def read(path):
    return json.loads(path.read_text(), object_pairs_hook=unique_keys)


def append(path, row):
    with path.open("a") as out:
        out.write(encode(row))


def fingerprint():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=HERE, text=True).strip()

    if git("status", "--porcelain", "--", ".", "../skyarm/upstream"):
        raise ValueError("Commit simulator and runner changes before a run")
    return dict(revision=git("rev-parse", "HEAD"), manifest_sha256=digest(MANIFEST),
                model_sha256=digest(MODEL), brief_sha256=digest(BRIEF),
                python=platform.python_version(), numpy=numpy.__version__, mujoco=mujoco.__version__,
                budgets=BUDGET, tolerances=TOLERANCE, requests=REQUEST_LIMIT, seconds=SECONDS)


def validate_sessions(sessions):
    # The operator must attest identities from the launcher, never from generated text.
    if set(sessions) != set(WORKERS):
        raise ValueError("Need three launcher records")
    for item in sessions.values():
        if (set(item) != {"id", "model", "exposed", "verified_by", "settings"}
                or not words(item["id"]) or item["model"] != ASTRA
                or not words(item["verified_by"]) or not words(item["settings"])
                or type(item["exposed"]) is not bool):
            raise ValueError("Missing launch evidence or wrong model")
    if len({s["id"].strip() for s in sessions.values()}) != 3:
        raise ValueError("Session IDs must be distinct")


def initialize(root, cases, sessions, blocker=None):
    if not blocker:
        validate_sessions(sessions)
    arm = Arm()
    for case in cases:
        for key in ("start_deg", "goal_deg"):
            if key in case:
                arm.targets(dict(zip(JOINTS, case[key], strict=True)), False)
        if "joint" in case:
            arm.targets({case["joint"]: case["value_deg"]}, False)
    run = dict(id=root.name, created=now(), sessions=sessions, blocker=blocker, books={},
               assignments=[{k: c[k] for k in ("id", "phase", "worker")} for c in cases],
               **fingerprint())
    root.mkdir(parents=True, exist_ok=False)
    for name in (*WORKERS, "shared", "cases"):
        (root / name).mkdir()
    save(root / "run.json", encode(run))
    save(root / "sessions.json", encode(sessions))
    save(root / "brief.md", BRIEF.read_text())
    summarize(root, run)
    return run


def outcome(root, case):
    return root / "cases" / (case["id"] + ".json")


def check_evidence(root, row):
    """A score needs its journal, including every decision and all verified samples."""
    events = [json.loads(line) for line in (root / row["worker"] / "events.jsonl").read_text().splitlines()]
    steps = [e for e in events if e["id"] == row["id"]]
    if not steps or steps[0]["stage"] != "reset" or not any(e["stage"] == "presented" for e in steps):
        raise ValueError("Missing opening evidence")
    actions = [e["action"] for e in steps if e["stage"] in ("action", "decision", "refused")]
    if actions != list(range(1, row["requests"] + 1)):
        raise ValueError("Incomplete action evidence")
    if row["id"].startswith("R") and steps[-1]["stage"] != "recovery":
        raise ValueError("Missing recovery evidence")
    for e in steps:
        if any(e[k] != row[k] for k in ("session", "worker", "phase", "run", "pid")):
            raise ValueError("Evidence identity mismatch")
        if e["stage"] not in ("presented", "decision", "refused", "timeout"):
            if not e["trajectory"] or not e["trajectory"]["verified"]:
                raise ValueError("Unverified trajectory")


def summarize(root, run):
    results = []
    for case in run["assignments"]:
        path = outcome(root, case)
        if path.exists():
            row = read(path)
            if any(row[k] != v for k, v in case.items()):
                raise ValueError("Result assignment mismatch")
            if row["status"] == "started":
                row.update(status="infrastructure_error", reason="interrupted after start")
                save(path, encode(row))
            if row.get("trace_complete"):
                check_evidence(root, row)
        else:
            row = dict(case, status="blocked", reason=run["blocker"] or "unstarted")
        results.append(row)
    if len(results) != 50 or len({r["id"] for r in results}) != 50:
        raise ValueError("Unreconciled results")
    save(root / "results.jsonl", "".join(map(encode, results)))
    save(root / "report.md", render(run, results))
    return results


def book(root, phase):
    return root / "shared" / {"P2": "v1.md", "E": "v2.md"}[phase]


def check_run(root, run, cases):
    validate_sessions(run["sessions"])
    if read(root / "sessions.json") != run["sessions"] or digest(root / "brief.md") != digest(BRIEF):
        raise ValueError("Session or worker brief changed")
    if any(run.get(k) != v for k, v in fingerprint().items()):
        raise ValueError("Frozen revision, manifest, prompt, runtime or budgets changed")
    if run["assignments"] != [{k: c[k] for k in ("id", "phase", "worker")} for c in cases]:
        raise ValueError("Changed assignments")
    for phase, expected in run["books"].items():
        if digest(book(root, phase)) != expected:
            raise ValueError("Frozen playbook changed")


def publish(root, run, phase, text):
    prior = PHASES[PHASES.index(phase) - 1]
    if prior != "P1" and prior not in run["books"]:
        raise ValueError("No prior playbook")
    if not text.strip() or phase in run["books"]:
        raise ValueError("Playbook empty or frozen")
    if any(not outcome(root, c).exists() or read(outcome(root, c))["status"] == "started"
           for c in run["assignments"] if c["phase"] == prior):
        raise ValueError("Finish the prior round first")
    path = book(root, phase)
    save(path, text)
    run["books"][phase] = digest(path)
    save(root / "run.json", encode(run))


def receive(channel, deadline):
    while time.monotonic() < deadline:
        for path in channel.glob("*.in"):
            raw = path.read_text()
            path.unlink()
            try:
                message = json.loads(raw, object_pairs_hook=unique_keys)
                encode(message)  # Reject nonfinite numbers before logging or acting.
            except (ValueError, OverflowError, RecursionError):
                message = {"invalid_json": raw[:4096]}
            return path.with_suffix(".out"), message
        time.sleep(0.02)
    return None, None


def run_worker(root, channel, cases, session, playbook):
    """A separate spawned process owns exactly one Arm and one channel."""
    arm = Arm()
    for index, case in enumerate(cases):
        path = outcome(root, case)
        folder = root / case["worker"]
        identity = dict(id=case["id"], worker=case["worker"], phase=case["phase"],
                        run=root.name, session=session["id"], worker_run=f"{root.name}-{case['worker']}",
                        pid=os.getpid())
        reply, message = receive(channel, time.monotonic() + SECONDS)
        if not reply:
            return  # Absent session. No case started or charged.
        if message != {"op": "next"}:
            save(reply, encode({"error": "Expected next. Pause for coordinator."}))
            return
        started = now()
        save(path, encode(dict(identity, started=started, status="started")))

        def record(event):
            row = dict(**identity, utc=now(), **event)
            append(folder / "events.jsonl", row)
            if event["stage"] == "decision" and case["phase"] != "E":
                lesson = event["command"].get("lesson")
                if words(lesson):
                    append(folder / "lessons.jsonl", dict(**identity, utc=row["utc"], lesson=lesson))

        trial = Trial(case, arm, record)
        first = last = None
        try:
            packet = trial.start()
            if index == 0:
                packet.update(brief=BRIEF.read_text().replace("{worker}", case["worker"]),
                              playbook=playbook, evaluation=case["phase"] == "E")
            save(reply, encode(packet))
            while not trial.status:
                reply, message = receive(channel, trial.deadline)
                if reply:
                    last = now()
                    first = first or last
                answer = trial.request(message)
                if not trial.status:
                    save(reply, encode(answer))
        except Exception as exc:
            trial.status, trial.reason = "infrastructure_error", f"{type(exc).__name__}: {exc}"
            trial.log("exception", None, {"error": trial.reason})
            answer = {"closed": True}
        result = dict(trial.result(), **identity, started=started, ended=now(),
                      first_request=first, last_request=last,
                      trace_complete=trial.status != "infrastructure_error")
        save(path, encode(result))
        if reply:
            save(reply, encode(dict(answer, phase_complete=index == len(cases) - 1)))


def phase_run(root, run, cases, phase):
    if phase != "P1" and phase not in run["books"]:
        raise ValueError("Review and publish the playbook first")
    if any(PHASES.index(p) > PHASES.index(phase) for p in run["books"]):
        raise ValueError("Round already sealed")
    playbook = book(root, phase).read_text() if phase != "P1" else ""
    processes = []
    handles = {}
    try:
        for worker, session in run["sessions"].items():
            todo = [c for c in cases if c["phase"] == phase and c["worker"] == worker
                    and not outcome(root, c).exists()]
            if not todo:
                continue
            handle = secrets.token_hex(10)
            handles[worker] = handle
            channel = CHANNELS / handle
            channel.mkdir(parents=True, mode=0o700)
            proc = multiprocessing.get_context("spawn").Process(
                target=run_worker, args=(root, channel, todo, session, playbook))
            proc.start()
            processes.append(proc)
        print(json.dumps(handles), flush=True)
        for proc in processes:
            proc.join()
        if any(proc.exitcode for proc in processes):
            raise RuntimeError("Worker process crashed. Review traces before resuming.")
    finally:
        for proc in processes:
            if proc.is_alive():
                proc.terminate()
            proc.join()
        summarize(root, run)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", help="Unique local run name")
    sub = parser.add_subparsers(dest="op", required=True)
    sub.add_parser("init").add_argument("sessions", type=Path)
    sub.add_parser("blocked").add_argument("reason")
    sub.add_parser("phase").add_argument("phase", choices=PHASES)
    publish_args = sub.add_parser("publish")
    publish_args.add_argument("phase", choices=("P2", "E"))
    publish_args.add_argument("file", type=Path)
    sub.add_parser("report")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.run):
        parser.error("Invalid run name")
    cases = load_manifest()
    root = RUNS / args.run
    if args.op in ("init", "blocked"):
        if args.op == "init":
            initialize(root, cases, read(args.sessions))
        else:
            initialize(root, cases, {}, args.reason)
        return
    with (root / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run = read(root / "run.json")
        if args.op != "report":
            check_run(root, run, cases)
        summarize(root, run)
        if args.op == "publish":
            publish(root, run, args.phase, args.file.read_text())
        elif args.op == "phase":
            phase_run(root, run, cases, args.phase)
        else:
            print((root / "report.md").read_text())


if __name__ == "__main__":
    main()
