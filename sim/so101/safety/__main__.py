"""Headless simulated bench. The clock owner never reads stdin or writes stdout."""

import argparse
from contextlib import nullcontext
import gzip
import json
from pathlib import Path
from queue import Empty, Queue
import sys
from threading import Thread
import time
from uuid import uuid4

from ..practice import unique_keys
from .accuracy import accuracy
from .bench import Bench, TICK_MS
from .rehearsal import rehearse, STOP


def invalid(value):
    raise ValueError("Non-finite number")


def client(reader, writer, inbox, replies):
    # One exchange at a time. Backpressure here cannot block physics.
    try:
        while line := reader.readline(4097):
            if len(line) > 4096:
                break
            try:
                request = json.loads(line, object_pairs_hook=unique_keys, parse_constant=invalid,
                                     parse_float=lambda v: invalid(v) if abs(float(v)) == float("inf")
                                     else float(v))
            except (ValueError, OverflowError, RecursionError):
                request = None
            inbox.put(request)
            print(json.dumps(replies.get(), allow_nan=False), file=writer, flush=True)
    finally:
        inbox.put(EOF)


EOF = object()


def session(bench, authorize, reader, writer):
    bench.start(authorize)
    inbox, replies = Queue(1), Queue(1)
    Thread(target=client, args=(reader, writer, inbox, replies), daemon=True).start()
    deadline = time.monotonic()
    while True:
        deadline += TICK_MS / 1000
        time.sleep(max(0, deadline - time.monotonic()))
        bench.tick()
        try:
            request = inbox.get_nowait()
        except Empty:
            continue
        if request is EOF:
            bench.command(STOP)
            for _ in range(1500 // TICK_MS):
                bench.tick()
            return
        replies.put_nowait(bench.command(request))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("session", "rehearse", "accuracy"))
    parser.add_argument("--authorize-sim", action="store_true", help="allow a validated simulated session")
    parser.add_argument("--trace", action="store_true", help="write private local simulation evidence")
    args = parser.parse_args()
    run = uuid4().hex
    path = Path(__file__).resolve().parents[1] / "Saved" / "safety" / run
    if args.trace:
        path.mkdir(parents=True)
        print(f"Local trace: {path}", file=sys.stderr)
    with (gzip.open(path / "trace.jsonl.gz", "xt", compresslevel=1) if args.trace
          else nullcontext()) as stream:
        def log(event):
            stream.write(json.dumps(event, allow_nan=False) + "\n")

        trace = log if args.trace else None
        if args.mode == "session":
            session(Bench(run, trace=trace), args.authorize_sim, sys.stdin, sys.stdout)
        else:
            study = accuracy if args.mode == "accuracy" else rehearse
            report = json.dumps(study(trace), allow_nan=False, indent=2)
            if args.trace:
                (path / "report.json").write_text(report + "\n")
            print(report)


if __name__ == "__main__":
    main()
