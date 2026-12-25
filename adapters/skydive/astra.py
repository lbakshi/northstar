"""Mac filming tools. Only an interactive, explicitly started session can pilot."""

import argparse
from contextlib import contextmanager
import fcntl
from getpass import getpass
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from .astra_board import Board, serve
from .filming_issues import FilmingIssues, _snapshot
from .issues import LABEL, IssueQueue


STATE = Path.home() / "Library/Application Support/Northstar/Astra"


@contextmanager
def exclusive(root):
    # Across all checkouts on this Mac, including detached worktrees.
    with (root / "session.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another Astra session owns this Mac") from None
        yield


def resolve(args, api):
    if args.goal:
        if args.issue or args.next:
            raise ValueError("Choose a direct goal or a GitHub issue")
        return args.goal, None
    if not (args.issue or args.next):
        raise ValueError("Supply a goal, --issue NUMBER or --next")
    active, waiting = api.snapshots()
    if active:
        raise RuntimeError("A goal is already claimed. Review the running issue first.")
    for item in waiting:
        if args.next or args.issue == item["number"]:
            return item["goal"], item
    raise ValueError(f"No matching open {LABEL} issue")


def approve(goal, steps, issue, *, slow_scan=False):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError("Physical start requires a terminal")
    print("Physical SO-101 · " + json.dumps(goal, ensure_ascii=True))
    if slow_scan:
        print("Slow scan · one base turn up to 64 counts (5.6°). No jaw or other joint commands.")
    else:
        print(f"Ordinary pilot · up to {steps} moves at normal speed.")
    print("One goal, five minutes. Wrist images go to your signed-in model.")
    print("Keep the workspace clear and an independent stop available. Ctrl+C cancels.")
    if issue:
        # resolve() selects only trusted, labelled issues. reserve() rechecks after credential lookup.
        print(f"GitHub #{issue['number']} · {LABEL} authorizes this goal. "
              "A verified result closes it. A stop removes it from the queue.")
    elif input("Type START to authorize this physical session: ") != "START":
        raise PermissionError("Physical session not started")
    # Do not look up a password during monitoring, rehearsal or a declined start.
    password = ""
    if sys.platform == "darwin":
        from .astra_peer import HOST
        try:
            secret = subprocess.run(
                ["/usr/bin/security", "find-internet-password", "-s", HOST,
                 "-a", "peer", "-p", "/login", "-r", "htps", "-w"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=20)
            if secret.returncode == 0:
                password = secret.stdout.rstrip("\r\n")
        except (OSError, subprocess.TimeoutExpired):
            pass
    if not password:
        password = getpass("Skydive peer password for skydive.northstar-bench.workers.dev: ")
    if not password:
        raise PermissionError("No peer password")
    return password


def perform(args, root, api):
    from .astra_guard import Guard
    from .astra_peer import connection, same_scene
    from .astra_session import run_goal, spatial

    physical = args.command == "supervised"
    slow_scan = physical and getattr(args, "slow_scan", False)
    steps = 1 if slow_scan else args.steps
    goal, item = resolve(args, api)
    queue = IssueQueue(root / "queue.json", api) if physical and item else None
    if queue and queue.seen(item):
        raise RuntimeError("A previously claimed issue cannot be replayed")
    password = approve(goal, steps, item, slow_scan=slow_scan) if physical else None
    current = None
    outcome = "stopped"
    if queue:
        item = api.reserve(item)
        queue.claim(item)
        current = lambda: queue.current(item)
    elif item:
        current = lambda: _snapshot(api.get(item["number"])) == item

    def announce(text):
        print(json.dumps(text, ensure_ascii=True), flush=True)
        if queue:
            tmp = root / "progress.new"
            tmp.write_text(json.dumps(dict(id=item["id"], time=time.time(), text=text)))
            tmp.replace(root / "progress.json")

    def work(arm, guard):
        return run_goal(arm, goal, steps, guard, physical=physical,
                        memory=root / ("physical.json" if physical else "rehearsal.json"),
                        mapper=lambda frames: spatial(frames, args.extra), announce=announce)

    try:
        with Guard(current) as guard:
            if physical:
                with connection(password, permitted=True, slow_scan=slow_scan) as arm:
                    result = work(arm, guard)
                    if queue and result == "done":
                        witness = arm.observe()
                        announce("Awaiting visual confirmation of the result")
                        if input("Type VERIFIED if the goal is visibly complete: ") != "VERIFIED":
                            return "stopped"
                        same_scene(witness, arm.observe())
            else:
                from sim.so101.planning.filming import Rehearsal
                result = work(Rehearsal(args.scene), guard)
            guard.confirm()
            outcome = result
            return result
    finally:
        if queue:
            # Only a confirmed result is closed. A stopped task cannot replay.
            if outcome == "done":
                if not queue.finish(item, outcome, publish=True):
                    raise InterruptedError("Issue changed at completion. Close was not confirmed.")
            else:
                queue.finish(item, "stopped")
                try:
                    api.withdraw(item)
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                    print("Review issue labels on GitHub. No automatic retry.", file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="command", required=True)
    modes.add_parser("demo", help="Interactive local examples only")
    modes.add_parser("inbox", help="Read the GitHub queue once")
    modes.add_parser("watch", help="Local GitHub monitor without pilot access")
    for mode in ("rehearse", "supervised"):
        description = (f"Run one physical goal. Trusted {LABEL} issues authorize motion without "
                       "typing START. Direct goals require START." if mode == "supervised" else None)
        run = modes.add_parser(mode, description=description)
        run.add_argument("goal", nargs="?")
        source = run.add_mutually_exclusive_group()
        source.add_argument("--issue", type=int)
        source.add_argument("--next", action="store_true")
        run.add_argument("--steps", type=int, choices=range(1, 13), default=6)
        run.add_argument("--extra", type=Path, help="Optional local camera snapshot JSON")
        if mode == "rehearse":
            run.add_argument("--scene", default="wrist", choices=(
                "wrist", "wrist-clear", "wrist-hidden", "wrist-occluded"))
        else:
            run.add_argument("--slow-scan", action="store_true",
                             help="Limit this session to one controller-paced base turn, overriding --steps")
    args = parser.parse_args(argv)
    os.umask(0o077)
    if args.command == "demo":
        serve(Board())
        return
    api = FilmingIssues()
    if args.command == "inbox":
        print(json.dumps(api.snapshots(), ensure_ascii=True))
    elif args.command == "watch":
        serve(Board(api, STATE / "progress.json"))
    else:
        STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
        with exclusive(STATE):
            print(perform(args, STATE, api))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("Interrupted. Check measured hold before any new session.")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Session ended. {error}")
