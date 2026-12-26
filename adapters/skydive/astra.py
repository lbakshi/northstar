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
from .astra_report import completion_comment, interruption_report, stop_comment
from .filming_issues import FilmingIssues
from .issues import LABEL, IssueQueue


STATE = Path.home() / "Library/Application Support/Northstar/Astra"
POLL_SECONDS = 30
IDLE_AFTER_SECONDS = 10 * 60
IDLE_POLL_SECONDS = 5 * 60


@contextmanager
def exclusive(root):
    # Across all checkouts on this Mac, including detached worktrees.
    with (root / "session.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another Astra session owns this Mac") from None
        yield


def resolve(args, api, *, queue=None):
    if args.goal is not None:
        if args.issue is not None or args.next:
            raise ValueError("Choose a direct goal or a GitHub issue")
        if not args.goal.strip():
            raise ValueError("Supply a nonblank goal")
        return args.goal, None
    if not (args.issue or args.next):
        raise ValueError("Supply a goal, --issue NUMBER or --next")
    active, waiting = api.snapshots()
    if active:
        raise RuntimeError("A goal is already claimed. Review the running issue first.")
    for item in waiting:
        if args.next and queue and queue.seen(item):
            continue
        if args.next or args.issue == item["number"]:
            return item["goal"], item
    raise ValueError(f"No matching open {LABEL} issue")


def require_terminal():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError("Physical start requires a terminal")


def approve(goal, steps, issue, *, slow_scan=False):
    """A direct supervised goal or a trusted task label approves this one session."""
    require_terminal()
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
              "Completion closes it automatically. A stop removes it from the queue.")
    # Monitoring and rehearsal never request peer credentials.
    return peer_password()


def peer_password():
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


def queue_notice(args):
    print(f"Physical SO-101 · watching {LABEL} issues. Motion can begin automatically.")
    print("After a reported task failure or stop, pickup continues with the next eligible issue.")
    print("Keep the bench attended, workspace clear and independent stop ready.")
    print("Wrist images go to your signed-in model. Each goal has five minutes.")
    print("Slow scan · one base turn per issue." if args.slow_scan else
          f"Ordinary pilot · up to {args.steps} moves per issue.")


def run_queue(args, root, api, *, control=None, password=None):
    """Refresh the whole queue after each confirmed task outcome."""
    if control is None:
        require_terminal()
        queue_notice(args)
        print("Ctrl+C ends the runner.")
    elif not password:
        raise PermissionError("Background startup requires a peer password")
    queue = IssueQueue(root / "queue.json", api)
    idle_since = time.monotonic()
    idle_status = None
    while True:
        if control is None:
            require_terminal()
        else:
            control.check()
            control.status = "checking GitHub"
        # Idle read errors can retry. Never repeat an action or an uncertain GitHub write.
        try:
            active, tasks = api.snapshots()
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            item = None
            status = "GitHub unavailable. Waiting for a fresh queue."
            stream = sys.stderr
        else:
            if active:
                raise RuntimeError("A goal is already claimed. Review the running issue first.")
            item = next((task for task in tasks if not queue.seen(task)), None)
            status = f"Waiting for eligible {LABEL} issues."
            stream = sys.stdout
        if item is None:
            elapsed = time.monotonic() - idle_since
            delay = IDLE_POLL_SECONDS if elapsed >= IDLE_AFTER_SECONDS else POLL_SECONDS
            message = f"{status} Checking every {delay} seconds."
            if message != idle_status:
                print(message, file=stream, flush=True)
                idle_status = message
            if control is None:
                time.sleep(delay)
            else:
                control.status = message
                control.stopped.wait(delay)
            continue

        idle_status = None
        print(f"GitHub #{item['number']} · {json.dumps(item['goal'], ensure_ascii=True)}", flush=True)
        if password is None:
            password = peer_password()
        if control is not None:
            control.check()
            control.status = f"working on GitHub #{item['number']}"
        run_selected(args, root, api, item["goal"], item, queue,
                     password=password, control=control)
        idle_since = time.monotonic()


def perform(args, root, api):
    physical = args.command == "supervised"
    if physical and getattr(args, "queue", False):
        return run_queue(args, root, api)
    queue = IssueQueue(root / "queue.json", api) if physical and args.goal is None else None
    goal, item = resolve(args, api, queue=queue)
    if queue and queue.seen(item):
        raise RuntimeError("A previously claimed issue cannot be replayed")
    return run_selected(args, root, api, goal, item, queue)


def run_selected(args, root, api, goal, item, queue, *, password=None, control=None):
    from .astra_guard import Guard
    from .astra_peer import ControllerNotReady, connection
    from .astra_session import RunProgress, run_goal, spatial

    physical = args.command == "supervised"
    slow_scan = physical and getattr(args, "slow_scan", False)
    steps = 1 if slow_scan else args.steps
    if physical and password is None:
        password = approve(goal, steps, item, slow_scan=slow_scan)
    current = None
    progress = RunProgress()
    if queue:
        if control is not None:
            control.check()
        waiting = item
        item = api.reserve(waiting)
        queue.claim(item, waiting=waiting)
        current = lambda: queue.current(item)
    elif item:
        current = lambda: api.snapshot(api.get(item["number"])) == item

    def announce(text):
        print(json.dumps(text, ensure_ascii=True), flush=True)
        if queue:
            tmp = root / "progress.new"
            tmp.write_text(json.dumps(dict(id=item["id"], time=time.time(), text=text)))
            tmp.replace(root / "progress.json")

    def work(arm, guard):
        progress.stage = "preparing the task"
        return run_goal(arm, goal, steps, guard, physical=physical, public_result=queue is not None,
                        attended_framing=getattr(args, "attended_framing", False),
                        watch_strand=getattr(args, "watch_strand", False),
                        progress=progress,
                        memory=root / ("physical.json" if physical else "rehearsal.json"),
                        mapper=lambda frames: spatial(frames, args.extra), announce=announce)

    controller_fault = False
    try:
        guard = Guard(current) if control is None else Guard(current, stopped=control.stopped.is_set)
        with guard:
            if physical:
                progress.stage = "connecting to Skydive"
                with connection(password, permitted=True, slow_scan=slow_scan) as arm:
                    try:
                        result = work(arm, guard)
                    finally:
                        # Closing the feeds can itself wake the reader with an error.
                        controller_fault = isinstance(getattr(arm, "error", None), BaseException)
                    if controller_fault:
                        raise RuntimeError("Interrupted Skydive stream") from arm.error
                    progress.stage = "disconnecting from Skydive"
            elif args.scene == "tree":
                from sim.so101.planning.tree_rehearsal import TreeRehearsal
                result = work(TreeRehearsal(), guard)
            else:
                from sim.so101.planning.filming import Rehearsal
                result = work(Rehearsal(args.scene), guard)
            progress.stage = "confirming the GitHub task after the session"
            guard.confirm()
    except (Exception, KeyboardInterrupt) as error:
        if queue:
            outcome, summary = interruption_report(
                error, progress, slow_scan=slow_scan,
                operator_stop=control is not None and control.stopped.is_set())
            advance = (getattr(args, "queue", False) and outcome == "failed"
                       and not controller_fault and not isinstance(error, ControllerNotReady)
                       and progress.attempted == progress.confirmed)
            if not advance:
                # An unconfirmed stop needs attention before any network waits.
                print("Session interrupted. Check the arm at the bench now.", file=sys.stderr, flush=True)
            try:
                reported = queue.finish(item, outcome, publish=True, summary=summary)
                if not reported:
                    print("Issue changed. Check GitHub before continuing.", file=sys.stderr)
                elif advance:
                    print(summary, file=sys.stderr, flush=True)
                    return outcome
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                print("Check the GitHub report and labels. No automatic retry.", file=sys.stderr)
        raise

    if queue:
        # Report only after disconnect. A publishing error is never a second task outcome.
        if result.outcome == "done":
            summary = completion_comment(result, slow_scan=slow_scan)
            if not queue.finish(item, "done", publish=True, summary=summary):
                raise InterruptedError("Issue changed at completion. Close was not confirmed.")
            print(f"Posted the summary and closed GitHub #{item['number']} as completed.")
        else:
            summary = stop_comment(result, slow_scan=slow_scan)
            if not queue.finish(item, "stopped", publish=True, summary=summary):
                raise InterruptedError("Issue changed. Stop report was not confirmed.")
    return result.outcome


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="command", required=True)
    modes.add_parser("demo", help="Interactive local examples only")
    modes.add_parser("inbox", help="Read the GitHub queue once")
    modes.add_parser("watch", help="Local GitHub monitor without pilot access")
    background = modes.add_parser("background", help="Check or stop the local background runner")
    background.add_argument("action", choices=("status", "stop"))
    retry = modes.add_parser("requeue", help="Allow one new claim of a reviewed, relabelled issue on this Mac")
    retry.add_argument("--issue", type=int, required=True)
    retry.add_argument("--title", required=True, help="Exact reviewed title of the waiting task")
    retry.set_defaults(goal=None, next=False)
    for mode in ("rehearse", "supervised"):
        description = (f"A direct goal or a trusted {LABEL} issue authorizes one physical task "
                       "and sharing wrist images with the signed-in model. Motion can begin "
                       "without further confirmation." if mode == "supervised" else None)
        run = modes.add_parser(mode, description=description)
        run.add_argument("goal", nargs="?")
        source = run.add_mutually_exclusive_group()
        source.add_argument("--issue", type=int)
        source.add_argument("--next", action="store_true")
        run.add_argument("--steps", type=int, choices=range(1, 13), default=6)
        run.add_argument("--extra", type=Path, help="Optional local camera snapshot JSON")
        if mode == "rehearse":
            run.add_argument("--scene", default="wrist", choices=(
                "wrist", "wrist-clear", "wrist-hidden", "wrist-occluded", "tree"))
        else:
            source.add_argument("--queue", action="store_true",
                                help="Pick up the next eligible issue after each confirmed task outcome")
            run.add_argument("--background", action="store_true",
                             help="Start --queue interactively and allow Terminal to close after startup")
            run.add_argument("--slow-scan", action="store_true",
                             help="Limit each goal to one controller-paced base turn, overriding --steps")
            run.add_argument("--attended-framing", action="store_true",
                             help="One camera goal only. Confirm the empty arm's full sweep and cables "
                                  "are clear, with an attendant at the independent stop. Fix the jaws.")
            run.add_argument("--watch-strand", action="store_true",
                             help="For attended framing after inspecting a loose strand at the bench. "
                                  "Require a separate, visible strand and check retreat direction.")
    args = parser.parse_args(argv)
    if getattr(args, "watch_strand", False) and not args.attended_framing:
        parser.error("Watching a known strand requires one attended framing session")
    if getattr(args, "attended_framing", False) and (
            args.queue or args.next or args.slow_scan or args.steps > 6):
        parser.error("Attended framing requires one named goal or issue and at most six ordinary moves")
    if getattr(args, "queue", False) and args.goal is not None:
        parser.error("--queue cannot be combined with a direct goal")
    if getattr(args, "background", False) and not args.queue:
        parser.error("--background requires --queue")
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
        if args.command == "background":
            from .astra_background import request
            print(request(STATE, args.action))
            return
        if getattr(args, "background", False):
            from .astra_background import start
            require_terminal()
            queue_notice(args)
            start(args)
            return
        with exclusive(STATE):
            if args.command == "requeue":
                goal, item = resolve(args, api)
                if goal != args.title:
                    raise ValueError("The queued title differs from the reviewed goal")
                IssueQueue(STATE / "queue.json", api).allow_requeue(item)
                print(f"#{item['number']} ready for one supervised claim on this Mac. No session started.")
                return
            print(perform(args, STATE, api))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("Interrupted. Check measured hold before any new session.")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Session ended. {error}")
