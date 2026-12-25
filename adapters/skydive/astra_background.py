"""One explicitly launched Mac queue. The local socket only accepts status and stop."""

import argparse
from contextlib import chdir, contextmanager, ExitStack
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import threading
import time

from . import astra


SOCKET = "bg.sock"
RESULT = "background.txt"


def start(args):
    """The launcher keeps the terminal through login. No secret in argv, env or files."""
    print("Keep Terminal open until startup finishes. Closing it afterwards will not stop Astra.")
    parent, child = socket.socketpair()
    with parent, child:
        process = subprocess.Popen(
            [sys.executable, "-B", "-m", "adapters.skydive.astra_background", str(child.fileno())],
            pass_fds=(child.fileno(),), start_new_session=True)
        child.close()
        parent.settimeout(10)
        ready = parent.recv(1)
        if ready == b"L":
            raise RuntimeError("Another Astra session owns this Mac")
        if ready != b"R":
            raise RuntimeError("Background runner could not start")
        password = astra.peer_password()
        astra.require_terminal()
        options = dict(steps=args.steps, slow_scan=args.slow_scan,
                       extra=str(args.extra) if args.extra else None)
        parent.sendall(json.dumps([password, options]).encode())
        parent.shutdown(socket.SHUT_WR)
        if parent.recv(1) != b"Y":
            raise RuntimeError("Startup unconfirmed. Check Astra Background Status.command.")
    print(f"Background runner started (process {process.pid}). You can close Terminal.")
    print("Stay at the bench. Use Astra Background Status.command or Stop Astra Background.command.")


class Control:
    def __init__(self):
        self.stopped = threading.Event()
        self.status = "starting"

    def check(self):
        if self.stopped.is_set():
            raise InterruptedError("Background stop requested")

    def serve(self, listener):
        try:
            while True:
                client, _ = listener.accept()
                with client:
                    try:
                        client.settimeout(1)
                        action = client.recv(16)
                        if action == b"stop":
                            self.stopped.set()
                        elif action != b"status":
                            continue
                        state = "stopping" if self.stopped.is_set() else self.status
                        client.sendall(state.encode())
                    except OSError:
                        continue
        finally:
            # Losing the local stop control must end the pilot too.
            self.stopped.set()


@contextmanager
def controls(root):
    # The Mac session lock is held before removing any stale socket.
    path = root / SOCKET
    path.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX) as listener:
        # AF_UNIX limits the address length, including long macOS home paths.
        with chdir(root):
            listener.bind(SOCKET)
        try:
            listener.listen()
            control = Control()
            threading.Thread(target=control.serve, args=(listener,), daemon=True).start()
            yield control
        finally:
            path.unlink(missing_ok=True)


def request(root, action):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(3)
        try:
            with chdir(root):
                client.connect(SOCKET)
        except (FileNotFoundError, ConnectionRefusedError):
            with astra.exclusive(root):
                return off_status(root)
        client.sendall(action.encode())
        reply = client.recv(1024).decode()
    if not reply:
        raise RuntimeError("Runner status unconfirmed. Check the bench.")
    if action == "status":
        return f"Background runner · {reply}"
    if reply != "stopping":
        raise RuntimeError("Stop unconfirmed. Check the bench.")
    # Wait for the peer to disconnect and issue cleanup to finish, never kill by PID.
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        try:
            with astra.exclusive(root):
                return off_status(root)
        except RuntimeError:
            time.sleep(.1)
    raise RuntimeError("Shutdown unconfirmed. Check the bench and use the independent stop.")


def off_status(root):
    result = root / RESULT
    last = " " + result.read_text() if result.exists() else ""
    return f"Background runner is off.{last} Check the arm at the bench."


def worker(link):
    astra.require_terminal()
    if link.family != socket.AF_UNIX or link.getpeername():
        raise PermissionError("Expected a private launcher connection")
    os.umask(0o077)
    # Detach all three descriptors before telling the launcher it can exit.
    with open(os.devnull, "r+b") as null:
        for fd in (0, 1, 2):
            os.dup2(null.fileno(), fd)
    root = astra.STATE
    with ExitStack() as session:
        try:
            session.enter_context(astra.exclusive(root))
        except RuntimeError:
            link.sendall(b"L")
            return
        link.sendall(b"R")
        with link.makefile("rb") as config:
            data = config.read()
        if not data:
            return  # The operator cancelled setup.
        password, options = json.loads(data)
        args = argparse.Namespace(command="supervised", queue=True, **options)
        if not password or args.steps not in range(1, 13) or type(args.slow_scan) is not bool:
            raise ValueError("Invalid launcher options")
        if args.extra:
            args.extra = Path(args.extra)
        control = session.enter_context(controls(root))
        signal.signal(signal.SIGTERM, signal.default_int_handler)
        result = root / RESULT
        result.write_text("Unexpected exit. Verify hold and check GitHub before restarting.")
        link.sendall(b"Y")
        link.close()
        try:
            astra.run_queue(args, root, astra.FilmingIssues(), control=control, password=password)
        except InterruptedError:
            if not control.stopped.is_set():
                raise
            result.write_text("Stop requested. Verify measured hold and issue state.")
        else:
            result.write_text("Task stopped. Review the issue before another session.")


if __name__ == "__main__":
    with socket.socket(fileno=int(sys.argv[1])) as channel:
        worker(channel)
