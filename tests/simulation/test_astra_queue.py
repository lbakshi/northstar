"""Exercise the supervised runner with synthetic GitHub, login and arm sessions."""

from contextlib import contextmanager
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from adapters.skydive import astra, astra_background, astra_peer, astra_session
from adapters.skydive.astra_session import GoalResult
from adapters.skydive.issues import IssueQueue
from tests.simulation.test_filming_issues import Fake, issue


class QueueRunner(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.api = Fake()
        self.sessions = []
        close_issue = self.api.close

        def close(number):
            self.assertEqual(self.sessions[-1][0], "disconnected")
            return close_issue(number)

        self.api.close = Mock(side_effect=close)

        @contextmanager
        def connection(password, *, permitted, slow_scan):
            self.assertTrue(permitted)
            self.assertEqual(password, "synthetic")
            self.sessions.append(("connected", slow_scan))
            try:
                yield object()
            finally:
                self.sessions.append(("disconnected", slow_scan))

        self.enterContext(patch.object(astra, "STATE", self.root))
        self.enterContext(patch.object(astra, "FilmingIssues", return_value=self.api))
        self.enterContext(patch.object(astra_peer, "connection", connection))
        self.enterContext(patch("os.umask"))
        self.enterContext(patch("sys.platform", "linux"))
        self.terminal = self.enterContext(patch("sys.stdin.isatty", return_value=True))
        self.enterContext(patch("sys.stdout.isatty", return_value=True))
        self.enterContext(patch("builtins.print"))
        self.enterContext(patch("builtins.input", side_effect=AssertionError("Unexpected prompt")))
        self.login = self.enterContext(patch.object(astra, "getpass", return_value="synthetic"))
        self.run_goal = astra_session.run_goal
        self.work = self.enterContext(patch.object(
            astra_session, "run_goal", return_value=GoalResult("done", 1, "The cap is visible")))
        # Simulate only the runner's clock. The active issue guard keeps its own timing.
        self.clock = self.enterContext(patch.object(astra, "time", wraps=time))
        self.clock.monotonic.return_value = 1000
        self.sleep = self.clock.sleep
        self.sleep.side_effect = KeyboardInterrupt

    def run_queue(self, *args):
        astra.main(["supervised", "--queue", *args])

    def labels(self, number):
        return {label["name"] for label in self.api.rows[number]["labels"]}

    def background(self, control):
        self.terminal.return_value = False
        args = SimpleNamespace(command="supervised", queue=True, steps=3, slow_scan=False, extra=None)
        astra.run_queue(args, self.root, self.api, control=control, password="synthetic")

    def test_background_stop_during_lookup_prevents_claim(self):
        control = astra_background.Control()

        def lookup():
            control.stopped.set()
            return [issue(1)]

        self.api.list = lookup
        with self.assertRaises(InterruptedError):
            self.background(control)
        self.assertEqual(self.api.calls, [])
        self.assertEqual(self.sessions, [])
        self.login.assert_not_called()

    def test_background_stop_reaches_moving_peer_and_blocks_next_goal(self):
        from tests.simulation.test_astra_director import decision
        from tests.simulation.test_astra_peer import MemorySocket, sample

        self.api.rows = {1: issue(1), 2: issue(2)}
        control = astra_background.Control()
        stops = []

        def work(arm, goal, steps, guard, **kwargs):
            self.assertIn("#1", control.status)
            # Load the collision model before starting the synthetic frame's freshness window.
            screen = astra_session.screen_path()
            socket = MemorySocket(sample(), settle=False)
            send = socket.send

            def stop_after_send(payload):
                send(payload)
                if socket.commands:
                    control.stopped.set()

            socket.send = stop_after_send
            with patch.object(astra_session, "screen_path", return_value=screen), \
                 astra_peer.Stream(socket, stops.append, permitted=True) as peer:
                kwargs["mapper"] = lambda _: dict(status="first", tracked_features=0)
                kwargs["model"] = lambda prompt, *_: decision(prompt, delta=[2, 0, 0, 0, 0, 0])
                self.run_goal(peer, goal, steps, guard, **kwargs)

        self.work.side_effect = work
        with self.assertRaisesRegex(InterruptedError, "Cancelled during travel"):
            self.background(control)
        self.assertEqual(len(stops), 1)
        self.work.assert_called_once()
        self.api.close.assert_not_called()
        self.assertEqual(self.api.rows[1]["state"], "open")
        self.assertEqual(self.labels(1), {"other", "astra-stopped"})
        note, = [fields[0] for path, _, fields in self.api.calls if path.endswith("/comments")]
        self.assertIn("operator interrupted", note)
        self.assertIn("attempted a movement", note)
        self.assertIn("could not confirm", note)
        self.assertEqual(self.labels(2), {"other", "astra-task"})

    def test_background_drains_queue_then_stop_interrupts_long_wait(self):
        control = astra_background.Control()
        self.api.rows = {1: issue(1), 2: issue(2)}
        waits = []

        def wait(delay):
            waits.append(delay)
            if len(waits) == 1:
                self.assertEqual(self.api.close.call_count, 2)
                self.clock.monotonic.return_value += 600
            else:
                control.stopped.set()

        with patch.object(control.stopped, "wait", side_effect=wait), self.assertRaises(InterruptedError):
            self.background(control)
        self.assertEqual(waits, [30, 300])
        self.assertEqual([c.args[0] for c in self.api.close.call_args_list], [1, 2])
        self.login.assert_not_called()
        self.sleep.assert_not_called()

    def test_idle_arrivals_sequential_close_and_next_batch_without_prompts(self):
        self.api.rows = {1: issue(1, author=999), 2: issue(2, labels=["other"])}
        polls = []

        def idle(seconds):
            self.assertEqual(seconds, 30)
            with self.assertRaises(RuntimeError), astra.exclusive(self.root):
                self.fail("The Mac lock was released while watching")
            polls.append(seconds)
            if len(polls) == 1:
                self.login.assert_not_called()
                self.assertEqual(self.sessions, [])
                self.api.rows.update({3: issue(3, created="c2", title="Second"),
                                      4: issue(4, created="c1", title="First")})
            elif len(polls) == 2:
                self.assertEqual(self.api.rows[3]["state"], "closed")
                self.assertEqual(self.api.rows[4]["state"], "closed")
                self.api.rows[5] = issue(5, title="Third")
            else:
                raise KeyboardInterrupt

        self.sleep.side_effect = idle
        with self.assertRaises(KeyboardInterrupt):
            self.run_queue("--steps", "3")
        self.assertEqual([c.args[1:3] for c in self.work.call_args_list],
                         [("First", 3), ("Second", 3), ("Third", 3)])
        self.assertEqual(self.sessions, [("connected", False), ("disconnected", False)] * 3)
        self.login.assert_called_once()
        self.assertEqual([c.args[0] for c in self.api.close.call_args_list], [4, 3, 5])
        for number in (3, 4, 5):
            self.assertEqual(self.api.rows[number]["state"], "closed")
            self.assertEqual(self.api.rows[number]["state_reason"], "completed")
            self.assertEqual(self.api.rows[number]["comments"], 1)
            self.assertEqual(self.labels(number), {"other", "astra-task", "astra-running"})
        self.assertEqual(self.labels(1), {"other", "astra-task"})
        self.assertEqual(self.labels(2), {"other"})
        with astra.exclusive(self.root):
            self.assertIsNone(self.api.snapshots()[0])

    def test_idle_backoff_then_immediate_batch_and_fresh_idle_window(self):
        self.api.rows = {1: issue(1, author=999)}
        waits = []

        def idle(seconds):
            waits.append(seconds)
            self.clock.monotonic.return_value += seconds
            if len(waits) == 21:
                self.login.assert_not_called()
                self.api.rows.update({2: issue(2), 3: issue(3)})
            elif len(waits) == 22:
                raise KeyboardInterrupt

        def work(*args, **kwargs):
            self.clock.monotonic.return_value += 240
            return GoalResult("done", 1, "The cap is visible")

        self.sleep.side_effect = idle
        self.work.side_effect = work
        with self.assertRaises(KeyboardInterrupt):
            self.run_queue()
        self.assertEqual(waits, [30] * 20 + [300, 30])
        self.assertEqual([c.args[0] for c in self.api.close.call_args_list], [2, 3])

    def test_idle_read_failure_and_recovery_use_elapsed_time(self):
        self.api.list = Mock(side_effect=[[], subprocess.TimeoutExpired("gh", 8), []])

        def idle(seconds):
            if self.sleep.call_count == 1:
                self.clock.monotonic.return_value += 600
            elif self.sleep.call_count == 2:
                self.clock.monotonic.return_value += seconds
            else:
                raise KeyboardInterrupt

        self.sleep.side_effect = idle
        with self.assertRaises(KeyboardInterrupt):
            self.run_queue()
        self.assertEqual([c.args[0] for c in self.sleep.call_args_list], [30, 300, 300])
        self.login.assert_not_called()

    def test_idle_timeout_retries_only_the_read_and_uses_fresh_queue(self):
        self.api.rows = {1: issue(1)}
        self.api.list = Mock(side_effect=subprocess.TimeoutExpired("gh", 8))

        def recover(seconds):
            self.assertEqual(seconds, 30)
            self.login.assert_not_called()
            self.api.list = lambda: list(self.api.rows.values())
            self.api.rows = {2: issue(2, title="After recovery")}
            self.sleep.side_effect = KeyboardInterrupt

        self.sleep.side_effect = recover
        with self.assertRaises(KeyboardInterrupt):
            self.run_queue()
        self.api.close.assert_called_once_with(2)
        self.assertEqual(self.work.call_args.args[1], "After recovery")

    def test_restart_skips_consumed_id_without_starving_unseen_issues(self):
        self.api.rows = {1: issue(1), 2: issue(2, title="Fresh")}
        queue = IssueQueue(self.root / "queue.json", self.api)
        queue.claim(self.api.reserve(self.api.snapshots()[1][0]))
        self.api.rows[1] = issue(1)
        with self.assertRaises(KeyboardInterrupt):
            self.run_queue("--slow-scan")
        self.work.assert_called_once()
        self.assertEqual(self.work.call_args.args[1:3], ("Fresh", 1))
        self.assertEqual(self.sessions, [("connected", True), ("disconnected", True)])
        self.assertIn("astra-task", self.labels(1))

    def test_one_reviewed_requeue_is_consumed_once(self):
        self.api.rows = {1: issue(1)}
        queue = IssueQueue(self.root / "queue.json", self.api)
        active = self.api.reserve(self.api.snapshots()[1][0])
        queue.claim(active)
        queue.finish(active, "stopped")
        self.api.rows[1] = issue(1, updated="u3")
        queue.allow_requeue(self.api.snapshots()[1][0])
        with self.assertRaises(KeyboardInterrupt):
            self.run_queue()
        self.api.rows[1] = issue(1, updated="u3")
        with self.assertRaises(KeyboardInterrupt):
            self.run_queue()
        self.work.assert_called_once()
        self.api.close.assert_called_once_with(1)

    def test_stop_reports_and_withdraws_before_picking_next_issue_immediately(self):
        self.api.rows = {1: issue(1, title="Blocked"), 2: issue(2, title="Withdrawn")}

        def work(arm, goal, *args, **kwargs):
            if goal == "Blocked":
                self.api.rows[2].update(state="closed", state_reason="not_planned")
                self.api.rows[3] = issue(3, title="Ready")
                return GoalResult("stopped", 0, "No view")
            return GoalResult("done", 0, "Clear")

        self.work.side_effect = work
        with self.assertRaises(KeyboardInterrupt):
            self.run_queue()
        self.assertEqual([call.args[1] for call in self.work.call_args_list], ["Blocked", "Ready"])
        self.assertEqual(self.labels(1), {"other", "astra-stopped"})
        self.assertEqual(self.api.rows[2]["state_reason"], "not_planned")
        self.api.close.assert_called_once_with(3)
        self.assertEqual(self.api.rows[1]["state"], "open")
        self.assertEqual(self.api.rows[1]["comments"], 1)
        self.assertIn("No view", self.api.calls[1][2][0])
        self.assertEqual(self.api.calls[2:6], [
            ("issues/1/labels", "POST", ("labels[]=astra-stopped",)),
            ("issues/1/labels/astra-task", "DELETE", ()),
            ("issues/1/labels/astra-running", "DELETE", ()),
            ("issues/3/labels", "POST", ("labels[]=astra-running",)),
        ])
        self.sleep.assert_called_once_with(30)

    def test_single_task_cancellation_fault_and_interruption_never_advance(self):
        for i, error in enumerate((InterruptedError, RuntimeError, KeyboardInterrupt), 1):
            with self.subTest(error=error):
                self.api.rows = {i: issue(i), 9: issue(9)}
                self.work.side_effect = error
                with self.assertRaises(error):
                    astra.main(["supervised", "--issue", str(i)])
                flag = "astra-failed" if error is RuntimeError else "astra-stopped"
                self.assertEqual(self.labels(i), {"other", flag})
                self.assertEqual(self.api.rows[i]["comments"], 1)
                self.assertEqual(self.api.rows[i]["state"], "open")
                self.assertIn("astra-task", self.labels(9))
                self.assertEqual(self.work.call_count, i)
        self.api.close.assert_not_called()

    def test_fault_report_has_no_private_error_or_unverified_movement_and_no_replay(self):
        self.api.rows = {1: issue(1), 2: issue(2)}
        failure = ConnectionError("private credentials @example")
        with patch.object(astra_peer, "connection", side_effect=failure), \
             self.assertRaises(ConnectionError) as caught:
            astra.main(["supervised", "--next"])
        self.assertIs(caught.exception, failure)
        self.work.assert_not_called()
        self.assertEqual(self.labels(1), {"other", "astra-failed"})
        note, = [f[0] for path, _, f in self.api.calls if path.endswith("/comments")]
        self.assertIn("connecting to Skydive", note)
        self.assertIn("connection failed", note)
        self.assertIn("did not attempt to move", note)
        self.assertNotIn("private", note)
        self.assertNotIn("@example", note)
        self.assertEqual(self.api.rows[1]["state"], "open")
        self.assertEqual(self.labels(2), {"other", "astra-task"})
        self.api.rows[1]["labels"].append({"name": "astra-task"})
        self.assertEqual([item["number"] for item in self.api.snapshots()[1]], [2])

    def test_foreground_advances_after_failure_and_stop_then_retries_only_on_relabel(self):
        self.api.rows = {1: issue(1, title="First"), 2: issue(2, title="Second"),
                         3: issue(3, title="Third")}
        done = GoalResult("done", 1, "Verified")
        self.work.side_effect = [TimeoutError("model"), GoalResult("stopped", 0, "Blocked"),
                                 done, GoalResult("stopped", 0, "Still blocked"), done]

        def idle(seconds):
            self.assertEqual(seconds, 30)
            self.assertEqual(self.labels(2), {"other", "astra-stopped"})
            self.assertEqual(self.api.rows[3]["state"], "closed")
            if self.sleep.call_count == 1:
                self.assertEqual(self.work.call_count, 3)
                self.assertEqual(self.labels(1), {"other", "astra-failed"})
                self.api.rows[1]["updated_at"] = "edit"
            elif self.sleep.call_count in (2, 3):
                self.assertEqual(self.work.call_count, self.sleep.call_count + 1)
                if self.sleep.call_count == 3:
                    self.assertEqual(self.labels(1), {"other", "astra-stopped"})
                self.api.relabel(1)
            else:
                raise KeyboardInterrupt

        self.sleep.side_effect = idle
        with self.assertRaises(KeyboardInterrupt):
            self.run_queue()
        self.assertEqual([call.args[1] for call in self.work.call_args_list],
                         ["First", "Second", "Third", "First", "First"])
        self.assertEqual(self.api.rows[1]["comments"], 3)
        self.assertEqual(self.api.rows[2]["comments"], 1)
        self.assertEqual(self.labels(1), {"other", "astra-task", "astra-running"})
        self.assertEqual([call.args[0] for call in self.api.close.call_args_list], [3, 1])
        self.assertEqual([state for state, _ in self.sessions], ["connected", "disconnected"] * 5)

    def test_background_failure_and_stop_advance_then_return_to_normal_polling(self):
        control = astra_background.Control()
        self.api.rows = {1: issue(1), 2: issue(2), 3: issue(3)}
        self.work.side_effect = [RuntimeError("failure"), GoalResult("stopped", 0, "No view"),
                                 GoalResult("done", 0, "Clear")]

        def wait(delay):
            self.assertEqual(delay, 30)
            self.assertIn("Waiting for eligible", control.status)
            self.assertEqual(self.labels(1), {"other", "astra-failed"})
            self.assertEqual(self.labels(2), {"other", "astra-stopped"})
            self.assertEqual(self.api.rows[3]["state"], "closed")
            control.stopped.set()

        with patch.object(control.stopped, "wait", side_effect=wait), self.assertRaises(InterruptedError):
            self.background(control)
        self.assertEqual(self.work.call_count, 3)
        self.assertEqual([row["comments"] for row in self.api.rows.values()], [1, 1, 1])
        self.api.close.assert_called_once_with(3)

    def test_empty_queue_after_stop_picks_up_new_work_even_if_stopped_issue_closes(self):
        self.api.rows = {1: issue(1)}
        self.work.side_effect = [GoalResult("stopped", 0, "Cannot see"), GoalResult("done", 0, "Clear")]

        def idle(delay):
            if self.sleep.call_count == 1:
                self.api.rows[1].update(state="closed", state_reason="not_planned")
                self.api.rows[2] = issue(2)
            else:
                raise KeyboardInterrupt

        self.sleep.side_effect = idle
        with self.assertRaises(KeyboardInterrupt):
            self.run_queue()
        self.assertEqual(self.api.rows[1]["state_reason"], "not_planned")
        self.assertEqual(self.work.call_count, 2)
        self.api.close.assert_called_once_with(2)

    def test_uncertain_withdrawal_ends_pickup_before_next_claim(self):
        self.api.rows = {1: issue(1), 2: issue(2)}
        self.work.side_effect = TimeoutError("controller timeout")
        call = self.api._call

        def lost_reply(endpoint, **kwargs):
            result = call(endpoint, **kwargs)
            if endpoint.endswith("/labels/astra-running"):
                return None
            return result

        with patch.object(self.api, "_call", side_effect=lost_reply), \
             self.assertRaisesRegex(TimeoutError, "controller timeout"):
            self.run_queue()
        self.sleep.assert_not_called()
        self.work.assert_called_once()
        self.assertEqual(self.labels(2), {"other", "astra-task"})

    def test_controller_fault_or_unconfirmed_movement_reports_then_ends_pickup(self):
        from tests.simulation.test_astra_peer import sample

        def work(arm, goal, *args, progress, **kwargs):
            if goal == "Check hold":
                arm.latest = sample(state="Moving")
                arm.observe()
            elif goal == "Lost feedback":
                arm.error = EOFError("Disconnected")
                return GoalResult("done", 0, "Clear")
            else:
                progress.attempted += 1
                raise RuntimeError("No confirmed settling")

        self.work.side_effect = work
        cases = [("Check hold", astra_peer.ControllerNotReady, "verified idle hold"),
                 ("Lost feedback", RuntimeError, "Interrupted Skydive stream"),
                 ("No feedback after send", RuntimeError, "No confirmed settling")]
        for i, (title, error, reason) in enumerate(cases, 1):
            self.api.rows = {i: issue(i, title=title), 9: issue(9)}
            peer = astra_peer.Stream(None, None, permitted=True)
            with self.subTest(title=title), patch.object(astra_peer, "connection") as connect:
                connect.return_value.__enter__.return_value = peer
                with self.assertRaisesRegex(error, reason):
                    self.run_queue()
                self.assertEqual(self.work.call_count, i)
                self.assertEqual(self.api.rows[i]["comments"], 1)
                self.assertEqual(self.labels(i), {"other", "astra-failed"})
                self.assertEqual(self.labels(9), {"other", "astra-task"})
        self.api.close.assert_not_called()
        self.sleep.assert_not_called()

    def test_next_skips_consumed_issue_in_front_of_a_valid_retry(self):
        self.api.rows = {1: issue(1), 2: issue(2, title="Retry this one")}
        self.work.side_effect = [KeyboardInterrupt, KeyboardInterrupt, GoalResult("done", 0, "Clear")]
        for number in (1, 2):
            with self.assertRaises(KeyboardInterrupt):
                astra.main(["supervised", "--issue", str(number)])
        self.api.rows[1] = issue(1)
        self.api.relabel(2)
        astra.main(["supervised", "--next"])
        self.assertEqual(self.work.call_args.args[1], "Retry this one")
        self.api.close.assert_called_once_with(2)

    def test_single_selectors_pick_up_relabels_after_restart_without_manual_permission(self):
        self.api.rows = {1: issue(1), 2: issue(2)}
        self.work.side_effect = [KeyboardInterrupt, RuntimeError("offline"), GoalResult("done", 0, "Clear")]
        with self.assertRaises(KeyboardInterrupt):
            self.run_queue()
        self.sleep.assert_not_called()
        self.api.relabel(1)
        with self.assertRaisesRegex(RuntimeError, "offline"):
            astra.main(["supervised", "--issue", "1"])
        self.api.relabel(1)
        astra.main(["supervised", "--next"])
        self.assertEqual(self.api.rows[1]["comments"], 3)
        self.assertEqual(self.api.rows[1]["state"], "closed")
        self.assertEqual(self.labels(2), {"other", "astra-task"})
        self.api.close.assert_called_once_with(1)

    def test_lost_failure_comment_reply_preserves_initial_fault_and_claim(self):
        self.api.rows = {1: issue(1), 2: issue(2)}
        self.work.side_effect = TimeoutError("decision timed out")
        comment = self.api.comment

        def lose_reply(number, body):
            self.assertEqual(self.sessions[-1][0], "disconnected")
            comment(number, body)
            raise OSError("lost reply")

        with patch.object(self.api, "comment", side_effect=lose_reply), \
             self.assertRaisesRegex(TimeoutError, "decision timed out"):
            self.run_queue()
        self.assertEqual(self.api.rows[1]["comments"], 1)
        self.assertEqual(len(self.api.calls), 2)
        self.assertEqual(self.labels(1), {"astra-task", "astra-running", "other"})
        self.assertEqual(self.labels(2), {"astra-task", "other"})
        self.api.close.assert_not_called()

    def test_delayed_stop_verifies_exact_comment_and_stable_issue_before_label_cleanup(self):
        call = self.api._call
        for number, mode in enumerate(("ok", "wrong-comment", "edited", "changed", "late", "done"), 1):
            self.api.calls.clear()
            self.api.rows = {number: issue(number)}
            self.work.return_value = GoalResult("done" if mode == "done" else "stopped", 0, "Checked")
            receipt = {}
            checks = []

            def rest(endpoint, **kwargs):
                if endpoint == f"issues/comments/{2000 + number}":
                    checks.append(endpoint)
                    if mode == "wrong-comment":
                        return dict(receipt, id=99)
                    if mode == "edited":
                        return dict(receipt, updated_at="2026-12-25T00:01:01Z")
                    if mode == "changed":
                        self.api.rows[number] = dict(self.api.rows[number], title="Different goal")
                    return dict(receipt)
                result = call(endpoint, **kwargs)
                if endpoint.endswith("/comments"):
                    posted = "2026-12-25T00:01:00Z"
                    receipt.update(result, created_at=posted, updated_at=posted)
                    self.api.rows[number]["updated_at"] = (
                        "2026-12-25T00:01:02Z" if mode == "late" else "2026-12-25T00:01:01Z")
                    return dict(receipt)
                return result

            with self.subTest(mode=mode), patch.object(self.api, "_call", side_effect=rest):
                args = ["supervised", "--issue", str(number)]
                if mode == "ok":
                    astra.main(args)
                    self.assertEqual(self.labels(number), {"other", "astra-stopped"})
                else:
                    with self.assertRaises(InterruptedError):
                        astra.main(args)
                    self.assertEqual(self.labels(number), {"other", "astra-task", "astra-running"})
                self.assertEqual(len(checks), 0 if mode in ("done", "late") else 1)
                self.assertEqual(self.api.rows[number]["comments"], 1)
                self.api.close.assert_not_called()

    def test_stop_report_stops_writes_after_manual_close_or_changed_flag(self):
        self.work.return_value = GoalResult("stopped", 1, "No safe view")
        call = self.api._call
        for i, phase in enumerate(("comment", "flag", "unconfirmed"), 1):
            self.api.calls.clear()
            self.api.rows = {i: issue(i), 9: issue(9)}

            def modify(endpoint, **kwargs):
                result = call(endpoint, **kwargs)
                if phase == "comment" and endpoint.endswith("/comments"):
                    self.api.rows[i].update(state="closed", state_reason="not_planned")
                if kwargs.get("fields") == ("labels[]=astra-stopped",):
                    if phase == "flag":
                        self.api.rows[i]["title"] = "Edited during reporting"
                    if phase == "unconfirmed":
                        self.api.rows[i]["labels"].remove({"name": "astra-stopped"})
                return result

            with self.subTest(phase=phase), patch.object(self.api, "_call", side_effect=modify), \
                 self.assertRaises((InterruptedError, RuntimeError)):
                self.run_queue()
            self.assertEqual(len(self.api.calls), 2 if phase == "comment" else 3)
            self.assertEqual(self.api.rows[i]["comments"], 1)
            self.assertIn("astra-running", self.labels(i))
            self.assertEqual(self.labels(9), {"other", "astra-task"})
        self.api.close.assert_not_called()

    def test_changed_issue_cannot_be_closed_or_followed_by_another(self):
        self.api.rows = {1: issue(1), 2: issue(2)}

        def edit(*args, **kwargs):
            self.api.rows[1]["title"] = "Changed during work"
            return GoalResult("done", 1, "The cap is visible")

        self.work.side_effect = edit
        with self.assertRaises(InterruptedError):
            self.run_queue()
        self.work.assert_called_once()
        self.api.close.assert_not_called()
        self.assertNotIn("astra-running", self.labels(2))
        self.assertEqual(self.api.rows[1]["comments"], 0)

    def test_manual_close_during_work_drops_claim_without_comment_or_next_task(self):
        self.api.rows = {1: issue(1), 2: issue(2)}

        def close_manually(*args, **kwargs):
            self.api.rows[1].update(state="closed", state_reason="not_planned")
            return GoalResult("done", 1, "The cap is visible")

        self.work.side_effect = close_manually
        with self.assertRaises(InterruptedError):
            self.run_queue()
        self.work.assert_called_once()
        self.assertEqual(self.api.calls, [("issues/1/labels", "POST", ("labels[]=astra-running",))])
        self.assertEqual(self.api.rows[1]["state_reason"], "not_planned")
        active, waiting = self.api.snapshots()
        self.assertIsNone(active)
        self.assertEqual([row["number"] for row in waiting], [2])

    def test_uncertain_comment_halts_without_closing_retrying_or_advancing(self):
        self.api.rows = {1: issue(1), 2: issue(2)}
        comment = self.api.comment

        def lost_reply(number, body):
            self.assertEqual(self.sessions[-1][0], "disconnected")
            comment(number, body)
            raise OSError("reply lost")

        with patch.object(self.api, "comment", side_effect=lost_reply), \
             self.assertRaisesRegex(RuntimeError, "comment was not confirmed"):
            self.run_queue()
        self.assertEqual(self.api.rows[1]["comments"], 1)
        self.assertEqual(self.api.rows[1]["state"], "open")
        self.assertEqual(self.labels(1), {"other", "astra-task", "astra-running"})
        self.assertEqual(self.labels(2), {"other", "astra-task"})
        self.api.close.assert_not_called()
        self.work.assert_called_once()
        self.sleep.assert_not_called()

    def test_manual_close_after_comment_preserves_the_manual_resolution(self):
        self.api.rows = {1: issue(1), 2: issue(2)}
        comment = self.api.comment

        def close_manually(number, body):
            posted = comment(number, body)
            self.api.rows[number].update(state="closed", state_reason="not_planned")
            return posted

        with patch.object(self.api, "comment", side_effect=close_manually), \
             self.assertRaisesRegex(InterruptedError, "Issue changed"):
            self.run_queue()
        self.api.close.assert_not_called()
        self.assertEqual(self.api.rows[1]["state_reason"], "not_planned")
        self.assertEqual(self.api.rows[1]["comments"], 1)
        self.assertIsNone(self.api.snapshots()[0])
        self.work.assert_called_once()
        self.assertNotIn("astra-running", self.labels(2))

    def test_unconfirmed_close_halts_before_next_claim(self):
        self.api.rows = {1: issue(1), 2: issue(2)}
        self.api.close.side_effect = OSError("reply lost")
        with self.assertRaises(RuntimeError):
            self.run_queue()
        self.api.close.assert_called_once_with(1)
        self.work.assert_called_once()
        self.assertEqual(self.api.rows[1]["comments"], 1)
        self.assertEqual(self.labels(2), {"other", "astra-task"})

    def test_active_claim_and_no_terminal_prevent_login(self):
        self.api.rows = {1: issue(1, running=True), 2: issue(2)}
        with self.assertRaisesRegex(RuntimeError, "claimed"):
            self.run_queue()
        self.terminal.return_value = False
        self.api.rows = {}
        with self.assertRaises(PermissionError):
            self.run_queue()
        with self.assertRaises(PermissionError), patch.object(astra_background, "start") as start:
            self.run_queue("--background")
        start.assert_not_called()
        self.login.assert_not_called()
        self.sleep.assert_not_called()

    def test_queue_rejects_other_sources_and_rehearsal(self):
        for args in (["supervised", "--queue", "--issue", "1"],
                     ["supervised", "--queue", "--next"],
                     ["supervised", "--background", "--next"],
                     ["supervised", "--background", "Direct goal"],
                     ["rehearse", "--background"],
                     ["supervised", "--queue", "Direct goal"],
                     ["rehearse", "--queue"]):
            with self.subTest(args=args), patch("sys.stderr"), self.assertRaises(SystemExit) as exit:
                astra.main(args)
            self.assertEqual(exit.exception.code, 2)
        self.login.assert_not_called()
        self.work.assert_not_called()
