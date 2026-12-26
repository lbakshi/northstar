"""Offline hook checks. Use a disposable home and synthetic messages."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
HOOKS = json.loads((ROOT / ".codex/hooks.json").read_text())["hooks"]


class Preferences(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.env = dict(os.environ, HOME=home.name)
        self.session, self.turn = str(uuid.uuid4()), str(uuid.uuid4())
        self.path = Path(home.name) / ".local/state/northstar/preferences/history.sqlite3"
        self.seed = [[self.session, str(uuid.uuid4()), 1, ["hold", "evidence", "sequence"]]]
        self.cli("import", data=self.seed)

    def cli(self, *args, data=None):
        return subprocess.check_output(["python3", "-I", ".codex/preferences.py", *args],
                                       cwd=ROOT, env=self.env, text=True, input=json.dumps(data))

    def fire(self, event, **fields):
        command = HOOKS[event][0]["hooks"][0]["command"]
        data = dict(hook_event_name=event, session_id=self.session, turn_id=self.turn, **fields)
        result = subprocess.check_output(["sh", "-c", command], cwd=ROOT / "tests",
                                         env=self.env, text=True, input=json.dumps(data))
        return json.loads(result or "{}")

    def test_replay_and_scope(self):
        self.cli("import", data=self.seed)
        self.assertIn("history 1 1", self.cli("report"))
        self.assertIn("deployment", str(self.fire("SessionStart")))
        self.assertFalse(self.fire("UserPromptSubmit", prompt="restart the desktop"))
        self.assertIn("powered", str(self.fire("UserPromptSubmit", prompt="restart the arm")))
        self.assertIn("known-clear", str(self.fire("UserPromptSubmit", prompt="Skydive sequence")))
        self.cli("mute", "hold")
        self.assertFalse(self.fire("UserPromptSubmit", prompt="restart the arm"))
        self.cli("unmute", "hold")
        self.assertIn("powered", str(self.fire("PreToolUse", tool_input={"command": "restart arm"})))

    def test_review_and_privacy(self):
        self.assertFalse(self.fire("UserPromptSubmit", prompt="password never persist-canary"))
        self.assertFalse(self.cli("review"))
        result = self.fire("UserPromptSubmit", prompt="Never restart the arm persist-canary")
        self.assertNotIn("powered", str(result))
        self.assertNotIn("persist-canary", str(result))
        self.assertIn(self.turn, self.cli("review"))
        self.cli("resolve", self.turn, "sequence")
        self.assertIn(self.turn, self.cli("sources", "sequence"))
        self.assertFalse(self.cli("review"))
        self.assertNotIn(b"persist-canary", self.path.read_bytes())
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / ".codex"
            folder.mkdir()
            command = HOOKS["SessionStart"][0]["hooks"][0]["command"]
            command = command.replace("$(git rev-parse --show-toplevel)", tmp)
            for changed in ("preferences.py", "preferences.json"):
                for name in ("preferences.py", "preferences.json"):
                    payload = (ROOT / ".codex" / name).read_bytes()
                    (folder / name).write_bytes(payload + (b" " if changed == name else b""))
                run = subprocess.run(["sh", "-c", command], env=self.env,
                                     input="{}", text=True, capture_output=True)
                self.assertNotEqual(run.returncode, 0)
                self.assertIn("Review Northstar", run.stderr)

    def test_outcomes(self):
        self.fire("PostToolUse", tool_response={"exit_code": 2, "output": "private-canary"})
        self.fire("PostToolUse", tool_response={"exit_code": 0})
        self.assertIn("systemMessage", self.fire("Stop"))
        self.fire("Stop")
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT calls,errors,stopped FROM outcome").fetchone(), (2, 1, 1))
        self.assertNotIn(b"private-canary", self.path.read_bytes())


if __name__ == "__main__":
    unittest.main()
