"""Offline process check for the supervised queue's background lifecycle."""

import fcntl
import os
from pathlib import Path
import pty
import select
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest


ROOT = Path(__file__).resolve().parents[2]
CLI = (sys.executable, "-B", "-m", "adapters.skydive.astra")


@unittest.skipUnless(os.name == "posix", "requires a POSIX PTY and flock")
class BackgroundLauncher(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.hooks = self.root / "hooks"
        self.hooks.mkdir()
        self.calls = self.root / "gh-calls"
        self.secret = "synthetic-peer-password-for-background-test"
        self._write_fakes()
        self.processes = []
        self.env = {
            "HOME": str(self.home),
            "PATH": str(self.bin) + os.pathsep + "/usr/bin:/bin",
            "PYTHONPATH": str(self.hooks) + os.pathsep + str(ROOT),
            "PYTHONDONTWRITEBYTECODE": "1",
            "ASTRA_TEST_CALLS": str(self.calls),
            "ASTRA_TEST_BIN": str(self.bin),
            "ASTRA_TEST_PYTHON": sys.executable,
            "ASTRA_TEST_SECRET": self.secret,
            "TMPDIR": str(self.root),
        }
        self.addCleanup(self._stop_test_children)

    def _write_fakes(self):
        (self.hooks / "sitecustomize.py").write_text('''\
import os
import socket
import subprocess
import sys

sys.platform = "darwin"  # Exercise the macOS credential path without contacting Keychain.

def audit(event, args):
    if event == "socket.connect" and args[0].family != socket.AF_UNIX:
        raise AssertionError("Network connection attempted")
    if event == "subprocess.Popen":
        executable = os.fspath(args[0])
        allowed = {os.environ["ASTRA_TEST_PYTHON"],
                   str(os.path.join(os.environ["ASTRA_TEST_BIN"], "gh")),
                   str(os.path.join(os.environ["ASTRA_TEST_BIN"], "codex")),
                   "gh", "codex"}
        if executable not in allowed:
            raise AssertionError("Unapproved subprocess: " + executable)

sys.addaudithook(audit)
original_run = subprocess.run
def safe_run(command, *args, **kwargs):
    if isinstance(command, (list, tuple)) and command and command[0] == "/usr/bin/security":
        return subprocess.CompletedProcess(command, 0, os.environ["ASTRA_TEST_SECRET"] + "\\n", "")
    return original_run(command, *args, **kwargs)
subprocess.run = safe_run
''')
        gh = self.bin / "gh"
        gh.write_text('''#!/bin/sh
printf '%s\\n' "$*" >> "$ASTRA_TEST_CALLS"
[ "$#" -eq 8 ] && [ "$1" = api ] && [ "$2" = --hostname ] &&
    [ "$3" = github.com ] &&
    [ "$4" = 'repos/lbakshi/northstar/issues?state=open&labels=astra-task&per_page=100' ] &&
    [ "$5" = --method ] && [ "$6" = GET ] &&
    [ "$7" = --paginate ] && [ "$8" = --slurp ] || exit 91
printf '[[]]\\n'
''')
        gh.chmod(0o700)
        codex = self.bin / "codex"
        codex.write_text("#!/bin/sh\nexit 91\n")
        codex.chmod(0o700)

    def _command(self, *args, timeout=8):
        return subprocess.run((*CLI, *args), cwd=ROOT, env=self.env,
                              text=True, capture_output=True, timeout=timeout)

    def _pty_command(self, *args):
        master, slave = pty.openpty()
        try:
            process = subprocess.Popen((*CLI, *args), cwd=ROOT, env=self.env,
                                       stdin=slave, stdout=slave, stderr=slave,
                                       start_new_session=True)
            self.processes.append(process)
        finally:
            os.close(slave)
        return process, master

    def _read_until(self, process, master, marker, timeout=12):
        output = bytearray()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            readable, _, _ = select.select([master], [], [], 0.1)
            if readable:
                try:
                    output.extend(os.read(master, 4096))
                except OSError:  # macOS reports EIO after the PTY writer closes.
                    pass
            if marker in output.decode(errors="replace") or process.poll() is not None:
                break
        return output.decode(errors="replace")

    def _stop_test_children(self):
        try:
            self._command("background", "stop", timeout=4)
        except (OSError, subprocess.TimeoutExpired):
            pass
        for process in self.processes:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=1)

    def test_cancelled_login_releases_worker_without_a_queue_read(self):
        self.env["ASTRA_TEST_SECRET"] = ""
        process, master = self._pty_command("supervised", "--queue", "--background")
        try:
            prompt = self._read_until(process, master, "Skydive peer password")
            self.assertIn("Skydive peer password", prompt)
            os.write(master, b"\n")
            self.assertNotEqual(process.wait(timeout=5), 0)
        finally:
            os.close(master)
        status = self._command("background", "status")
        self.assertIn("Background runner is off", status.stdout)
        self.assertFalse(self.calls.exists())

    def test_terminal_can_close_then_status_duplicate_start_and_idle_stop(self):
        process, master = self._pty_command("supervised", "--queue", "--background")
        try:
            startup = self._read_until(process, master, "Background runner started")
            self.assertIn("Background runner started", startup)
            self.assertEqual(process.wait(timeout=5), 0, startup)
        finally:
            os.close(master)

        deadline = time.monotonic() + 5
        while True:
            status = self._command("background", "status")
            if status.returncode == 0 and "waiting" in status.stdout.lower():
                break
            if time.monotonic() >= deadline:
                self.fail(f"Runner did not stay active after PTY closure: {status}")
            time.sleep(0.1)
        self.assertIn("Background runner", status.stdout)

        duplicate, duplicate_master = self._pty_command("supervised", "--queue", "--background")
        try:
            rejection = self._read_until(duplicate, duplicate_master, "Session ended")
            self.assertNotEqual(duplicate.wait(timeout=5), 0, rejection)
            self.assertIn("Another Astra session", rejection)
        finally:
            os.close(duplicate_master)
        self.assertIn("waiting", self._command("background", "status").stdout.lower())

        started = time.monotonic()
        stopped = self._command("background", "stop", timeout=8)
        self.assertEqual(stopped.returncode, 0, stopped.stdout + stopped.stderr)
        self.assertLess(time.monotonic() - started, 8)
        off = self._command("background", "status")
        self.assertEqual(off.returncode, 0, off.stdout + off.stderr)
        self.assertIn("Background runner is off", off.stdout)

        lock = self.home / "Library/Application Support/Northstar/Astra/session.lock"
        with lock.open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(handle, fcntl.LOCK_UN)
        state = lock.parent
        self.assertFalse(any(self.secret in path.read_text(errors="replace")
                             for path in state.rglob("*") if path.is_file()))
        self.assertTrue(self.calls.exists(), "No synthetic GitHub GET was observed")
        self.assertTrue(all("--method GET" in line and "issues?" in line
                            for line in self.calls.read_text().splitlines()))


if __name__ == "__main__":
    unittest.main()
