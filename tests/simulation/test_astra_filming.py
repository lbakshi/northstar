"""Synthetic issue → decision → measured feedback, with no live service calls."""

from argparse import Namespace
from contextlib import nullcontext
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from adapters.skydive import astra, astra_peer, astra_session
from adapters.skydive.astra_board import Board
from adapters.skydive.astra_guard import Guard
from adapters.skydive.issues import IssueQueue
from sim.so101.planning.filming import Rehearsal
from tests.simulation.test_filming_issues import Fake, issue
from tests.simulation.test_astra_peer import MemorySocket, sample


class Filming(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.api = Fake(issue(1), issue(2))

    def test_clear_waiting_then_cancel_active_across_two_views(self):
        active = self.api.reserve(self.api.snapshots()[1][0])
        queue = IssueQueue(self.root / "queue", self.api)
        queue.claim(active)
        first, second = Board(self.api), Board(self.api)
        first.refresh()
        second.refresh()
        view = first.snapshot()
        first.request(dict(op="clear", session=view["session"],
                           ids=[v["id"] for v in view["waiting"]]))
        self.assertTrue(queue.current(active))
        second.refresh()
        self.assertEqual(second.snapshot()["waiting"], [])
        second.request(dict(op="cancel", session=second.session, id=view["active"]["id"]))
        self.assertFalse(queue.current(active))
        first.refresh()
        self.assertIsNone(first.snapshot()["active"])
        self.assertNotIn("astra-running", [label["name"] for label in self.api.rows[1]["labels"]])
        self.assertTrue(all(row["state"] == "open" for row in self.api.rows.values()))

    def test_old_snapshot_cannot_clear_a_changed_task_or_start_a_move(self):
        board = Board(self.api)
        board.refresh()
        view = board.snapshot()
        self.api.rows[1]["title"] = "Another goal"
        with self.assertRaises(RuntimeError):
            board.request(dict(op="clear", session=view["session"],
                               ids=[v["id"] for v in view["waiting"]]))
        self.assertFalse(board.snapshot()["online"])
        with self.assertRaises(RuntimeError):
            board.request(dict(op="move", session=view["session"]))
        self.assertEqual(self.api.calls, [])

    def test_cancel_during_model_suppresses_dispatch(self):
        arm = Rehearsal()
        valid = True

        def model(prompt, jpeg, cancelled):
            nonlocal valid
            valid = False
            observation = json.loads(prompt.splitlines()[-1])["observation"]
            return dict(observation_id=observation["observation_id"], action="move",
                        delta=[8, 0, 0, 0, 0, 0], reason="Second view")

        with Guard(lambda: valid) as guard, self.assertRaises(InterruptedError):
            astra_session.run_goal(arm, "Observe", 2, guard, model=model,
                                   mapper=lambda _: dict(status="first", tracked_features=0),
                                   announce=lambda _: None)
        self.assertEqual(arm.step, 0)

    def test_tracking_changes_the_next_prompt_in_simulation(self):
        arm = Rehearsal()
        seen = []
        memory = self.root / "simulation.json"

        def model(prompt, jpeg, cancelled):
            scene = json.loads(prompt.splitlines()[-1])
            seen.append((jpeg, scene))
            move = len(seen) == 1
            return dict(observation_id=scene["observation"]["observation_id"],
                        action="move" if move else "done", reason="Inspect cap",
                        delta=[8, 0, 0, 0, 0, 0] if move else [0]*6)

        with Guard() as guard:
            result = astra_session.run_goal(arm, "Inspect cap", 1, guard, model=model,
                        memory=memory, mapper=lambda _: dict(status="first", tracked_features=0),
                        announce=lambda _: None)
        self.assertEqual(result, "done")
        self.assertEqual(arm.step, 1)
        self.assertNotEqual(seen[0][0], seen[1][0])
        self.assertEqual(seen[1][1]["recent_outcomes"], json.loads(memory.read_text()))
        self.assertEqual(seen[1][1]["completed_moves_in_this_task"], 1)

    def test_no_implicit_physical_start_or_concurrent_runner(self):
        with astra.exclusive(self.root), self.assertRaises(RuntimeError):
            with astra.exclusive(self.root):
                self.fail()
        with patch("sys.stdin.isatty", return_value=False), self.assertRaises(PermissionError):
            astra.approve("Observe", 1, None)

    def test_scan_mode_constrains_advice_and_requires_one_supervised_start(self):
        screen = Mock(wraps=astra_session.screen_path())
        args = Namespace(command="supervised", goal="Find another view", steps=6, next=False,
                         issue=None, extra=None, slow_scan=True)
        initial = sample()
        initial.update(slow_scan=dict(version=1, limit_counts=64, active=False),
                       bounds=[[-80, 100]] * 6)
        socket = MemorySocket(initial)
        session = astra_peer.Stream(socket, self.fail, permitted=True, slow_scan=True)

        def model(prompt, jpeg, cancelled):
            self.assertIn("Slow scan only", prompt)
            scene = json.loads(prompt.splitlines()[-1])
            first = scene["completed_moves_in_this_task"] == 0
            self.assertEqual(scene["budget"]["remaining_moves"], int(first))
            bounds = scene["observation"]["relative_travel_bounds_counts"]
            self.assertEqual(bounds[1:], [[0, 0]] * 5)
            if first:
                self.assertEqual(bounds[0], [-64, 64])
            return dict(observation_id=scene["observation"]["observation_id"],
                        action="move" if first else "done", reason="Inspect cap",
                        delta=[54, 0, 0, 0, 0, 0] if first else [0] * 6)

        runner = astra_session.run_goal
        with patch.object(astra, "approve", return_value="synthetic") as approve, \
             patch.object(astra_peer, "connection", return_value=session) as connect, \
             patch.object(astra_session, "screen_path", return_value=screen), \
             patch.object(astra_session, "spatial", return_value=dict(status="first", tracked_features=0)), \
             patch.object(astra_session, "run_goal", side_effect=lambda *a, **kw: runner(*a, **kw, model=model)):
            self.assertEqual(astra.perform(args, self.root, self.api), "done")
        approve.assert_called_once_with(args.goal, 1, None, slow_scan=True)
        connect.assert_called_once_with("synthetic", permitted=True, slow_scan=True)
        self.assertEqual(screen.call_args.args[1], [54, 0, 0, 0, 0, 0])
        self.assertEqual([m["action"] for m in socket.commands], ["scan", "watch"])

    def test_no_keychain_until_start_and_lookup_is_host_scoped(self):
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True), \
             patch("builtins.input", side_effect=["no", "START"]), patch("builtins.print"), \
             patch("sys.platform", "darwin"), patch("subprocess.run") as lookup:
            with self.assertRaises(PermissionError):
                astra.approve("Observe", 1, None)
            lookup.assert_not_called()
            lookup.return_value = Namespace(stdout="synthetic\n", returncode=0)
            self.assertEqual(astra.approve("Observe", 1, None), "synthetic")
            args = lookup.call_args.args[0]
            self.assertIn(astra_peer.HOST, args)
            self.assertIn("/login", args)
            self.assertIn("peer", args)

    def test_only_verified_completion_closes_an_issue(self):
        args = Namespace(command="supervised", goal=None, issue=1, next=False, steps=2, extra=None)
        before = sample()

        class Synthetic:
            def observe(self):
                return before

        def close(number):
            self.api.rows[number]["state"] = "closed"
            return self.api.rows[number]

        self.api.close = close
        with patch.object(astra, "approve", return_value="synthetic"), \
             patch.object(astra_peer, "connection", return_value=nullcontext(Synthetic())), \
             patch.object(astra_session, "run_goal", return_value="done"), \
             patch("builtins.input", side_effect=["VERIFIED", "no"]):
            self.assertEqual(astra.perform(args, self.root, self.api), "done")
            self.assertEqual(self.api.rows[1]["state"], "closed")
            args.issue = 2
            self.assertEqual(astra.perform(args, self.root, self.api), "stopped")
            self.assertEqual(self.api.rows[2]["state"], "open")
            self.assertEqual(self.api.snapshots(), (None, []))

    def test_expired_confirmation_latches_even_after_recovery(self):
        with patch("adapters.skydive.astra_guard.time.monotonic", side_effect=[1, 6, 6]):
            guard = Guard(lambda: True)
            self.assertTrue(guard.cancelled())
            self.assertTrue(guard.cancelled())
