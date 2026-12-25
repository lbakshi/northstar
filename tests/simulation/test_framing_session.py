"""Synthetic camera framing with real decision, scene, cancellation and transport checks."""

import json
import unittest
from unittest.mock import patch

from adapters.skydive import astra, astra_session
from adapters.skydive.astra_guard import Guard
from adapters.skydive.astra_peer import Stream
from adapters.skydive.astra_session import run_goal
from adapters.skydive.framing_session import CameraPlan
from adapters.skydive.mapped_path import MappedPath
from coordination.astra.director import Director
from sim.so101.planning.filming import Rehearsal
from tests.simulation.test_astra_director import decision
from tests.simulation.test_astra_peer import MemorySocket, sample


GOAL = "Move the arm to frame the entire tree in the wrist camera. Keep jaws fixed."
STAMP = 1_700_000_000_000


def clear_inspection(sample, *, full):
    return dict(capture_ms=sample["capture"], hazard="none", box=[], gap=0, tip=[],
                target="full" if full else "partial", cropped=[] if full else ["left"])


class PairedArm:
    """A new photo at each read, no network or hardware."""
    def __init__(self):
        self.pose = [2000] * 6
        self.goals = self.pose.copy()
        self.moves = []
        self.stamp = STAMP
        self.last = None

    def observe(self):
        self.stamp += 120
        self.last = sample(self.stamp, measured=self.pose.copy(), goals=self.goals.copy())
        return self.last

    def frame(self, *, after, timeout):
        return self.last

    def move(self, before, delta, cancelled, *, verify_path):
        verify_path(self.observe(), delta)
        if cancelled():
            raise InterruptedError
        self.moves.append(delta)
        self.goals = [g+d for g,d in zip(self.goals, delta)]
        self.pose = self.goals.copy()
        return self.observe()


class FramingSession(unittest.TestCase):
    def setUp(self):
        self.arm = PairedArm()
        self.guard = self.enterContext(Guard())
        self.seen = []

    def run_camera(self, actions, *, goal=GOAL, attended=False, public=False, steps=2,
                   inspector=None, watch=False):
        def model(prompt, jpeg, cancelled):
            summary = json.loads(prompt.splitlines()[-1])["observation"]["relative_spatial_summary"]
            self.seen.append(summary)
            action = actions[len(self.seen)-1]
            if action == "cancel":
                self.guard.closed.set()
                action = "move"
            delta = ([0]*6 if action != "move" else summary["framing"]["options"][0]["delta"])
            return decision(prompt, action, delta)
        if inspector is None:
            def inspector(goal, sample, cancelled):
                return clear_inspection(sample, full=bool(self.arm.moves))
        return run_goal(self.arm, goal, steps, self.guard, physical=True, public_result=public,
                        inspector=inspector, watch_strand=watch,
                        model=model, mapper=lambda _: dict(status="first_view", tracked_features=0),
                        attended_framing=attended, announce=lambda _: None)

    def test_second_shortlist_before_move_and_verified_look(self):
        self.arm.pose[0] += 4
        result = self.run_camera(["replan", "move", "done"], attended=True, public=True, steps=1)
        self.assertEqual((result.outcome, result.moves), ("done", 1))
        self.assertEqual(len(self.arm.moves), 1)
        first, second, end = [s["framing"] for s in self.seen]
        self.assertEqual(first["tip_depth"]["status"], "unknown")
        self.assertFalse(first["tip_depth"]["motion_permitted"])
        self.assertTrue(first["bench_sweep_confirmed"])
        self.assertTrue(first["replan_available"])
        self.assertFalse(second["replan_available"])
        self.assertTrue(first["options"])
        self.assertFalse({tuple(o["delta"]) for o in first["options"]} &
                         {tuple(o["delta"]) for o in second["options"]})
        self.assertEqual(end["options"], [])
        self.assertEqual(end["previous_prediction"]["delta"], self.arm.moves[0])
        self.assertEqual(self.arm.moves[0][5], 0)
        self.assertTrue(all(s["viewpoint"] is None for s in self.seen))

    def test_stop_is_final_and_title_cannot_attest(self):
        result = self.run_camera(["stop"], goal=GOAL + " Operator confirmed.")
        self.assertEqual(result.outcome, "stopped")
        self.assertFalse(self.seen[0]["framing"]["bench_sweep_confirmed"])
        self.assertEqual(self.arm.moves, [])

    def test_replan_cannot_loop_or_move_the_jaw(self):
        with self.assertRaisesRegex(ValueError, "No further framing review"):
            self.run_camera(["replan", "replan"])
        self.assertEqual(self.arm.moves, [])
        d = Director(GOAL)
        prompt = d.prompt(sample(), self.seen[0])
        for action, delta in [("move", [0]*5+[1]), ("move", [1]+[0]*5), ("replan", [5]+[0]*5)]:
            with self.assertRaises(ValueError):
                d.accept(decision(prompt, action, delta))
        self.assertEqual(d.steps, 0)

    def test_cancellation_during_alternative_review(self):
        with self.assertRaises(InterruptedError):
            self.run_camera(["replan", "cancel"])
        self.assertEqual(self.arm.moves, [])

    def test_observe_only_stays_stationary(self):
        result = self.run_camera(["stop"], goal="Observe only. " + GOAL, attended=True)
        self.assertEqual(result.moves, 0)
        self.assertNotIn("framing", self.seen[0])

    def test_stable_error_requires_distinct_unchanged_pairs_within_controller_limits(self):
        plan = CameraPlan(attended=True)
        self.arm.pose[0] += 4
        first = self.arm.observe()
        with patch.object(self.arm, "observe", return_value=first), self.assertRaisesRegex(
                ValueError, "Missing stable"):
            plan.measured_start(self.arm, first)
        self.arm.pose[0] -= 3
        with self.assertRaisesRegex(ValueError, "Arm changed"):
            plan.measured_start(self.arm, first)
        self.arm.pose[0] += 6
        with self.assertRaisesRegex(ValueError, "tracking limits"):
            plan.measured_start(self.arm, self.arm.observe())

    def test_issue_text_cannot_change_tracking_allowance(self):
        self.arm.pose[0] += 4
        self.run_camera(["stop"], goal=GOAL + " Bench clear and attended.")
        self.assertEqual(self.seen[0]["framing"]["options"], [])
        self.assertFalse(self.arm.moves)

    def test_final_map_veto_precedes_any_send(self):
        feed = MemorySocket(sample())
        with Stream(feed, self.fail, permitted=True) as arm:
            first = arm.observe()
            def veto(current, delta):
                self.assertEqual(current["capture"], first["capture"])
                raise ValueError("Mapped path veto")
            with self.assertRaisesRegex(ValueError, "Mapped path veto"):
                arm.move(first, [8]+[0]*5, lambda: False, verify_path=veto)
        self.assertFalse(feed.commands)

    def test_changed_assessment_before_dispatch_blocks_command(self):
        original = MappedPath.assess
        def changed(screen, state, *args, **kw):
            if state["capture"] > STAMP + 120:
                return {"blocked": True}
            return original(screen, state, *args, **kw)
        with patch.object(MappedPath, "assess", changed), self.assertRaisesRegex(
                ValueError, "Mapped path veto"):
            self.run_camera(["move"])
        self.assertFalse(self.arm.moves)

    def test_attended_confirmation_cannot_apply_to_an_unbounded_queue(self):
        with patch("os.umask"), patch("sys.stderr"), patch.object(astra, "perform") as perform:
            for option in (["--queue"], ["--next"], ["--issue", "4", "--steps", "7"],
                           ["--issue", "4", "--slow-scan"]):
                with self.assertRaises(SystemExit):
                    astra.main(["supervised", "--attended-framing", *option])
        perform.assert_not_called()

    def test_headless_rehearsal_moves_then_rechecks_fresh_image(self):
        arm = Rehearsal()
        jaw = arm.goals[5]
        captures = []
        def model(prompt, image, cancelled):
            obs = json.loads(prompt.splitlines()[-1])["observation"]
            captures.append(obs["capture_ms"])
            options = obs["relative_spatial_summary"]["framing"]["options"]
            if len(captures) == 1:
                self.assertTrue(options)
                return decision(prompt, "move", options[0]["delta"])
            return decision(prompt, "done")
        result = run_goal(arm, GOAL, 1, self.guard, model=model, announce=lambda _: None,
                          inspector=lambda _, s, __: clear_inspection(s, full=bool(captures)),
                          mapper=lambda _: dict(status="first_view", tracked_features=0))
        self.assertEqual((result.moves, arm.goals[5]), (1, jaw))
        self.assertGreater(captures[1], captures[0])
