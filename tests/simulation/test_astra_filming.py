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
from adapters.skydive.astra_session import GoalResult
from adapters.skydive.issues import IssueQueue
from sim.so101.planning.filming import Rehearsal
from tests.simulation.test_astra_director import decision
from tests.simulation.test_filming_issues import Fake, issue
from tests.simulation.test_astra_peer import MemorySocket, sample


class Filming(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.api = Fake(issue(1), issue(2))

    def prepare_screen(self):
        # First-time model loading can outlast a synthetic wrist frame's freshness window.
        screen = astra_session.screen_path()
        self.enterContext(patch.object(astra_session, "screen_path", return_value=screen))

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
        self.assertEqual(result, GoalResult("done", 1, "Inspect cap"))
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
        item = self.api.snapshots()[1][0]
        with patch("sys.stdin.isatty", return_value=False), self.assertRaises(PermissionError):
            astra.approve(item["goal"], 1, item)

    def test_direct_scan_runs_once_without_confirmation_and_constrains_advice(self):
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
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True), \
             patch("sys.platform", "linux"), patch.object(astra, "getpass", return_value="synthetic") as login, \
             patch("builtins.input", side_effect=AssertionError("Unexpected confirmation")), \
             patch.object(astra_peer, "connection", return_value=session) as connect, \
             patch.object(astra_session, "screen_path", return_value=screen), \
             patch.object(astra_session, "spatial", return_value=dict(status="first", tracked_features=0)), \
             patch.object(astra_session, "run_goal", side_effect=lambda *a, **kw: runner(*a, **kw, model=model)):
            self.assertEqual(astra.perform(args, self.root, self.api), "done")
        login.assert_called_once()
        connect.assert_called_once_with("synthetic", permitted=True, slow_scan=True)
        self.assertEqual(screen.call_args.args[1], [54, 0, 0, 0, 0, 0])
        self.assertEqual([m["action"] for m in socket.commands], ["scan", "watch"])

    def test_supervised_goal_authorizes_one_session_with_host_scoped_login(self):
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True), \
             patch("builtins.input", side_effect=AssertionError("Unexpected confirmation")), \
             patch("builtins.print"), patch("os.umask"), patch("sys.platform", "darwin"), \
             patch("subprocess.run") as lookup, \
             patch.object(astra, "STATE", self.root), patch.object(astra, "FilmingIssues", return_value=self.api), \
             patch.object(astra_peer, "connection", return_value=nullcontext(object())) as connect, \
             patch.object(astra_session, "run_goal", return_value=GoalResult("done", 1, "The cap is visible")) as run:
            lookup.return_value = Namespace(stdout="synthetic\n", returncode=0)
            astra.main(["supervised", "Inspect the cap", "--steps", "2"])
            lookup.assert_called_once()
            args = lookup.call_args.args[0]
            self.assertIn(astra_peer.HOST, args)
            self.assertIn("/login", args)
            self.assertIn("peer", args)
            connect.assert_called_once_with("synthetic", permitted=True, slow_scan=False)
            run.assert_called_once()
            self.assertEqual(run.call_args.args[1:3], ("Inspect the cap", 2))
            self.assertTrue(run.call_args.kwargs["physical"])
            self.assertEqual(self.api.calls, [])

    def test_missing_blank_or_conflicting_goal_cannot_authorize_a_session(self):
        with patch("os.umask"), patch.object(astra, "STATE", self.root), \
             patch.object(astra, "FilmingIssues", return_value=self.api), \
             patch.object(astra, "approve") as approve, patch.object(astra_peer, "connection") as connect, \
             patch.object(astra_session, "run_goal"):
            for source in ([], [""], ["  "], ["", "--next"], ["Inspect", "--next"],
                           ["Inspect", "--issue", "0"], ["Inspect", "--issue", "1"]):
                with self.subTest(source=source), self.assertRaises(ValueError):
                    astra.main(["supervised", *source])
            approve.assert_not_called()
            connect.assert_not_called()
            self.assertEqual(self.api.calls, [])

    def test_ineligible_issue_cannot_reach_approval_or_connection(self):
        args = Namespace(command="supervised", goal=None, issue=1, next=False, steps=2, extra=None)
        with patch.object(astra, "approve") as approve, patch.object(astra_peer, "connection") as connect:
            for row in (issue(1, labels=["astra-task-extra"], title="astra-task"),
                        issue(1, author=999), issue(1, pr=True), dict(issue(1), state="closed")):
                with self.subTest(row=row), self.assertRaisesRegex(ValueError, "No matching open"):
                    astra.perform(args, self.root, Fake(row, issue(2)))
            approve.assert_not_called()
            connect.assert_not_called()

    def test_label_removed_during_login_prevents_claim_and_connection(self):
        args = Namespace(command="supervised", goal=None, issue=None, next=True, steps=2, extra=None)

        def login(prompt):
            self.api.rows[1]["labels"] = []
            return "synthetic"

        with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True), \
             patch("sys.platform", "linux"), patch.object(astra, "getpass", side_effect=login), \
             patch("builtins.print"), patch("builtins.input") as prompt, \
             patch.object(astra_peer, "connection") as connect:
            with self.assertRaisesRegex(RuntimeError, "Issue state changed"):
                astra.perform(args, self.root, self.api)
            prompt.assert_not_called()
            connect.assert_not_called()
            self.assertEqual(self.api.calls, [])

    def test_issue_and_next_close_completed_goals_without_input_or_label_removal(self):
        args = Namespace(command="supervised", goal=None, issue=2, next=False, steps=2, extra=None)
        self.api.rows[2] = issue(2, author=38051882, title="Inspect the cap")
        arm = Mock(error=None, slow_scan=False)
        arm.observe.side_effect = sample
        runner = astra_session.run_goal

        def done(prompt, jpeg, cancelled):
            self.assertIn("public on GitHub", prompt)
            return decision(prompt, action="done", reason="The cap is visible")

        with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True), \
             patch("sys.platform", "linux"), patch.object(astra, "getpass", return_value="synthetic"), \
             patch.object(astra_peer, "connection", return_value=nullcontext(arm)) as connect, \
             patch.object(astra_session, "spatial", return_value=dict(status="first", tracked_features=0)), \
             patch.object(astra_session, "run_goal", side_effect=lambda *a, **kw: runner(*a, **kw, model=done)) as run, \
             patch("builtins.print"), patch("builtins.input") as prompt:
            self.assertEqual(astra.perform(args, self.root, self.api), "done")
            connect.assert_called_once_with("synthetic", permitted=True, slow_scan=False)
            self.assertEqual(run.call_args.args[1], "Inspect the cap")
            self.assertEqual([item["number"] for item in self.api.snapshots()[1]], [1])
            args.issue, args.next, args.slow_scan = None, True, True
            arm.slow_scan = True
            self.assertEqual(astra.perform(args, self.root, self.api), "done")
            connect.assert_called_with("synthetic", permitted=True, slow_scan=True)
            self.assertEqual(run.call_args.args[1:3], ("Film wrist", 1))
            prompt.assert_not_called()
        self.assertEqual(self.api.snapshots(), (None, []))
        note = ("**Astra completed this task.**\n\n"
                "I checked the wrist camera view without moving the arm.\n\n"
                "**Outcome**\n\nThe cap is visible")
        self.assertEqual(self.api.calls, [
            ("issues/2/labels", "POST", ("labels[]=astra-running",)),
            ("issues/2/comments", "POST", ("body=" + note,)),
            ("issues/2", "PATCH", ("state=closed", "state_reason=completed")),
            ("issues/1/labels", "POST", ("labels[]=astra-running",)),
            ("issues/1/comments", "POST", ("body=" + note,)),
            ("issues/1", "PATCH", ("state=closed", "state_reason=completed")),
        ])
        for row in self.api.rows.values():
            self.assertEqual(row["state"], "closed")
            self.assertEqual([label["name"] for label in row["labels"]],
                             ["astra-task", "other", "astra-running"])

    def test_summary_counts_only_this_goal_and_omits_private_feedback(self):
        args = Namespace(command="supervised", goal=None, issue=1, next=False, steps=2, extra=None)
        (self.root / "physical.json").write_text(json.dumps(["Private lesson from another goal"]))
        self.prepare_screen()
        socket = MemorySocket(sample())
        arm = astra_peer.Stream(socket, self.fail, permitted=True)
        runner = astra_session.run_goal

        def model(prompt, jpeg, cancelled):
            observation = json.loads(prompt.splitlines()[-1])
            if not observation["completed_moves_in_this_task"]:
                return decision(prompt, delta=[8, 0, 0, 0, 0, 0], reason="Private planning detail")
            return decision(prompt, action="done", reason="The red cap is visible from both views.")

        with patch.object(astra, "approve", return_value="synthetic"), patch("builtins.print"), \
             patch.object(astra_peer, "connection", return_value=arm), \
             patch.object(astra_session, "spatial", return_value=dict(status="first", tracked_features=0)), \
             patch.object(astra_session, "run_goal", side_effect=lambda *a, **kw: runner(*a, **kw, model=model)):
            self.assertEqual(astra.perform(args, self.root, self.api), "done")
        self.assertEqual([cmd["action"] for cmd in socket.commands], ["move", "watch"])
        note, = [fields[0] for path, _, fields in self.api.calls if path == "issues/1/comments"]
        self.assertIn("one movement command", note)
        self.assertIn("The red cap is visible from both views.", note)
        self.assertNotIn("Private", note)
        self.assertNotIn("capture", note)
        self.assertNotIn("synthetic", note)

    def test_scan_summary_excludes_unsafe_model_text(self):
        for reason in ("@someone", "Close #1", "[visit](https://example.org)",
                       "secret token", "Private\n> second line", "![image](data:...)"):
            with self.subTest(reason=reason):
                note = astra.completion_comment(GoalResult("done", 1, reason), slow_scan=True)
                self.assertIn("one slow base turn", note)
                self.assertNotIn(reason, note)
                self.assertIn("final wrist view", note)
                stop = astra.stop_comment(GoalResult("stopped", 1, reason), slow_scan=True)
                self.assertIn("one slow base turn", stop)
                self.assertNotIn(reason, stop)
                self.assertIn("could not verify", stop)
                self.assertNotIn("judged the goal complete", stop)

    def test_move_refusal_reports_attempt_separately_from_verified_feedback(self):
        args = Namespace(command="supervised", goal=None, issue=1, next=False, steps=2, extra=None)
        self.prepare_screen()
        socket = MemorySocket(sample(), refuse=True)
        stops = []
        arm = astra_peer.Stream(socket, stops.append, permitted=True)
        runner = astra_session.run_goal

        def model(prompt, jpeg, cancelled):
            return decision(prompt, delta=[8, 0, 0, 0, 0, 0], reason="Private plan")

        with patch.object(astra, "approve", return_value="synthetic"), patch("builtins.print"), \
             patch.object(astra_peer, "connection", return_value=arm), \
             patch.object(astra_session, "spatial", return_value=dict(status="first", tracked_features=0)), \
             patch.object(astra_session, "run_goal", side_effect=lambda *a, **kw: runner(*a, **kw, model=model)), \
             self.assertRaisesRegex(RuntimeError, "Interrupted Skydive stream"):
            astra.perform(args, self.root, self.api)
        self.assertEqual(stops, [arm.window])
        self.assertEqual([cmd["action"] for cmd in socket.commands], ["move"])
        self.assertEqual(socket.controller, [])
        note, = [fields[0] for path, _, fields in self.api.calls if path.endswith("/comments")]
        self.assertIn("attempted a movement", note)
        self.assertIn("could not confirm", note)
        self.assertIn("refused the command or its receipt did not match", note)
        self.assertNotIn("I sent one", note)
        self.assertNotIn("Private", note)
        self.assertEqual(self.api.rows[1]["state"], "open")
        self.assertIn({"name": "astra-failed"}, self.api.rows[1]["labels"])

    def test_timeout_after_feedback_reports_only_this_runs_confirmed_move(self):
        args = Namespace(command="supervised", goal=None, issue=1, next=False, steps=2, extra=None)
        self.prepare_screen()
        arm = astra_peer.Stream(MemorySocket(sample()), self.fail, permitted=True)
        runner = astra_session.run_goal

        def model(prompt, jpeg, cancelled):
            if json.loads(prompt.splitlines()[-1])["completed_moves_in_this_task"]:
                raise TimeoutError("private model diagnostic")
            return decision(prompt, delta=[8, 0, 0, 0, 0, 0], reason="Private plan")

        with patch.object(astra, "approve", return_value="synthetic"), patch("builtins.print"), \
             patch.object(astra_peer, "connection", return_value=arm), \
             patch.object(astra_session, "spatial", return_value=dict(status="first", tracked_features=0)), \
             patch.object(astra_session, "run_goal", side_effect=lambda *a, **kw: runner(*a, **kw, model=model)), \
             self.assertRaises(TimeoutError):
            astra.perform(args, self.root, self.api)
        note, = [fields[0] for path, _, fields in self.api.calls if path.endswith("/comments")]
        self.assertIn("timed out", note)
        self.assertIn("one movement command", note)
        self.assertIn("requesting a decision", note)
        self.assertNotIn("private", note.lower())
        self.assertNotIn("capture", note)

    def test_session_deadline_and_feedback_loss_are_faults_even_when_the_model_is_cancelled(self):
        for fault in ("deadline", "stream"):
            arm = Mock(error=None, slow_scan=False)
            arm.observe.side_effect = sample
            progress = astra_session.RunProgress()
            clock = Mock()
            clock.monotonic.return_value = 1

            def model(prompt, jpeg, cancelled):
                if fault == "deadline":
                    clock.monotonic.return_value += 300
                else:
                    arm.error = OSError("private stream details")
                self.assertTrue(cancelled())
                raise InterruptedError("Decision cancelled")

            with self.subTest(fault=fault), Guard() as guard, patch.object(astra_session, "time", clock), \
                 self.assertRaises(InterruptedError) as caught:
                astra_session.run_goal(arm, "Observe", 1, guard, physical=True, model=model, progress=progress,
                                       mapper=lambda _: dict(status="first", tracked_features=0),
                                       announce=lambda _: None)
            outcome, note = astra.interruption_report(caught.exception, progress, slow_scan=False)
            self.assertEqual(outcome, "failed")
            self.assertIn("five-minute" if fault == "deadline" else "feedback stream", note)
            self.assertNotIn("private", note)
            arm.move.assert_not_called()

    def test_changed_scene_vetoes_done_and_stopped_goal_stays_open(self):
        args = Namespace(command="supervised", goal=None, issue=None, next=True, steps=2, extra=None)
        arm = Mock(error=None, slow_scan=False)
        arm.observe.side_effect = [sample(), sample(generation="changed"), sample()]
        actions = iter(["done", "stop"])
        runner = astra_session.run_goal

        def model(prompt, jpeg, cancelled):
            self.assertIn("done or stop", prompt)
            return decision(prompt, action=next(actions), reason="The cap is hidden.")

        with patch.object(astra, "approve", return_value="synthetic"), patch("builtins.print"), \
             patch.object(astra_peer, "connection", return_value=nullcontext(arm)), \
             patch.object(astra_session, "spatial", return_value=dict(status="first", tracked_features=0)), \
             patch.object(astra_session, "run_goal", side_effect=lambda *a, **kw: runner(*a, **kw, model=model)):
            with self.assertRaisesRegex(ValueError, "Arm changed"):
                astra.perform(args, self.root, self.api)
            self.assertEqual(astra.perform(args, self.root, self.api), "stopped")
        self.assertEqual(self.api.snapshots(), (None, []))
        for number, flag in [(1, "astra-failed"), (2, "astra-stopped")]:
            row = self.api.rows[number]
            self.assertEqual(row["state"], "open")
            self.assertEqual(row["labels"], [{"name": "other"}, {"name": flag}])
            self.assertEqual(row["comments"], 1)
        failure, stop = [fields[0] for path, _, fields in self.api.calls if path.endswith("/comments")]
        self.assertIn("final scene", failure)
        self.assertNotIn("cap is hidden", failure)
        self.assertIn("The cap is hidden.", stop)
        self.assertIn("without moving", stop)

    def test_unconfirmed_close_does_not_withdraw_or_claim_another_issue(self):
        args = Namespace(command="supervised", goal=None, issue=None, next=True, steps=2, extra=None)
        with patch.object(astra, "approve", return_value="synthetic"), \
             patch.object(astra_peer, "connection", return_value=nullcontext(object())), \
             patch.object(astra_session, "run_goal", return_value=GoalResult("done", 1, "The cap is visible")), \
             patch.object(self.api, "close", return_value=dict(issue(2), state="closed")) as close, \
             self.assertRaisesRegex(RuntimeError, "close was not confirmed"):
            astra.perform(args, self.root, self.api)
        close.assert_called_once_with(1)
        self.assertEqual([(path, method) for path, method, _ in self.api.calls],
                         [("issues/1/labels", "POST"), ("issues/1/comments", "POST")])
        active, waiting = self.api.snapshots()
        self.assertEqual(active["number"], 1)
        self.assertEqual([row["number"] for row in waiting], [2])

    def test_rehearsal_done_leaves_github_untouched(self):
        args = Namespace(command="rehearse", goal=None, issue=None, next=True, steps=2,
                         extra=None, scene="wrist")
        with patch.object(astra_session, "run_goal", return_value=GoalResult("done", 1, "The cap is visible")):
            self.assertEqual(astra.perform(args, self.root, self.api), "done")
        self.assertEqual(self.api.calls, [])
        self.assertEqual(len(self.api.snapshots()[1]), 2)

    def test_expired_confirmation_latches_even_after_recovery(self):
        with patch("adapters.skydive.astra_guard.time.monotonic", side_effect=[1, 6, 6]):
            guard = Guard(lambda: True)
            self.assertTrue(guard.cancelled())
            self.assertTrue(guard.cancelled())

    def test_reviewed_requeue_stays_idle_until_one_new_supervised_claim(self):
        path = self.root / "queue.json"
        queue = IssueQueue(path, self.api)
        first = self.api.reserve(self.api.snapshots()[1][0])
        queue.claim(first)
        queue.finish(first, "stopped")
        self.api.withdraw(first)
        self.api.rows[1] = issue(1, updated="u3")
        self.api.calls.clear()
        cmd = ["requeue", "--issue", "1", "--title"]
        args = Namespace(command="supervised", goal=None, issue=1, next=False, steps=2, extra=None)
        with patch.object(astra, "STATE", self.root), patch("builtins.print"), \
             patch.object(astra, "FilmingIssues", return_value=self.api), \
             patch.object(astra, "approve", return_value="test") as approve, \
             patch.object(astra_peer, "connection", return_value=nullcontext(object())) as connect, \
             patch.object(astra_session, "run_goal", return_value=GoalResult("stopped", 0, "No view")) as run:
            with self.assertRaisesRegex(RuntimeError, "previously claimed"):
                astra.perform(args, self.root, self.api)
            with self.assertRaisesRegex(ValueError, "reviewed goal"):
                astra.main(cmd + ["A different title"])
            astra.main(cmd + ["Film wrist"])
            self.assertEqual(self.api.calls, [])
            approve.assert_not_called()
            connect.assert_not_called()
            run.assert_not_called()
            self.assertEqual(astra.perform(args, self.root, self.api), "stopped")
            self.api.rows[1] = issue(1, updated="u4")
            with self.assertRaisesRegex(RuntimeError, "previously claimed"):
                astra.perform(args, self.root, self.api)
            self.assertEqual(connect.call_count, 1)
            self.assertEqual(run.call_count, 1)
