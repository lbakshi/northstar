"""Regression checks for simulation clearance, observation binding and isolation."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from adapters.skydive import astra
from adapters.skydive.astra_guard import Guard
from adapters.skydive.astra_session import GoalResult, run_goal
from adapters.skydive.framing_session import CameraPlan, PRACTICE_INSTRUCTIONS
from adapters.skydive.task_scene import TaskScene
from sim.so101.planning.tree_rehearsal import TreeRehearsal
from tests.simulation.test_astra_director import decision
from tests.simulation.test_framing_session import GOAL, clear_inspection


class TreeRehearsalTests(unittest.TestCase):
    def test_tree_scene_is_only_available_to_rehearsal(self):
        with (TemporaryDirectory() as root, patch.object(astra, "STATE", Path(root)),
              patch("os.umask"), patch("sys.stderr"), patch("builtins.print"),
              patch("adapters.skydive.astra_peer.connection") as peer,
              patch("adapters.skydive.astra_session.run_goal",
                    return_value=GoalResult("stopped", 0, "Test")) as run):
            astra.main(["rehearse", "--scene", "tree", GOAL])
            self.assertIsInstance(run.call_args.args[0], TreeRehearsal)
            self.assertFalse(run.call_args.kwargs["physical"])
            with self.assertRaises(SystemExit):
                astra.main(["supervised", "--scene", "tree", GOAL])
            run.assert_called_once()
            peer.assert_not_called()

    def test_partial_view_receives_checked_options_and_measured_stereo(self):
        arm = TreeRehearsal()
        jaw = arm.goals[-1]
        observations = []

        def inspect(_, sample, cancelled):
            return dict(clear_inspection(sample, full=False), cropped=["top", "left"])

        def choose(prompt, jpeg, cancelled):
            self.assertTrue(prompt.startswith(PRACTICE_INSTRUCTIONS))
            obs = json.loads(prompt.splitlines()[-1])["observation"]
            scene = obs["relative_spatial_summary"]
            observations.append(scene["task_scene"])
            self.assertNotIn("inside", scene)
            self.assertEqual(scene["task_scene"]["clearance"], "unknown")
            self.assertFalse(scene["framing"]["bench_sweep_confirmed"])
            options = scene["framing"]["options"]
            for option in options:
                self.assertFalse(option["motion_permitted"])
                self.assertTrue(option["practice_sweep"]["passed"])
                self.assertEqual(option["practice_sweep"]["capture_ms"], obs["capture_ms"])
            # Deterministic protocol test. Only the separate opt-in check uses Astra.
            if len(observations) == 3:
                self.assertFalse(options)
                return decision(prompt, "stop")
            self.assertTrue(options)
            return decision(prompt, "move", options[0]["delta"])

        with Guard() as guard:
            result = run_goal(arm, GOAL, 2, guard, inspector=inspect, model=choose,
                              mapper=lambda _: dict(status="first_view", tracked_features=0),
                              announce=lambda _: None)
        self.assertEqual((result.outcome, result.moves), ("stopped", 2))
        self.assertEqual(arm.goals[-1], jaw)
        self.assertEqual(observations[0]["point_count"], 0)
        self.assertEqual(observations[1]["matched_now"], 0)
        self.assertGreaterEqual(observations[2]["matched_now"], 8)
        self.assertGreater(arm.scores[-1]["inside"], arm.scores[0]["inside"])
        self.assertFalse(arm.arm.observe()["contacts"])

    def test_check_does_not_move_and_can_be_invalidated(self):
        arm = TreeRehearsal()
        start = arm.observe()
        delta = [-8, 0, 0, 8, 0, 0]
        options = [dict(delta=delta)]
        idle = lambda: False
        with self.assertRaises(ValueError):
            arm.move(start, delta, idle)
        self.assertTrue(arm.practice_sweeps(start, options, idle))
        with self.assertRaises(InterruptedError):
            arm.move(start, delta, lambda: True)
        with self.assertRaises(ValueError):
            arm.move(start, delta, idle)
        self.assertTrue(arm.practice_sweeps(start, options, idle))
        with self.assertRaises(ValueError):
            arm.move(dict(start), delta, idle)
        self.assertTrue(arm.practice_sweeps(start, options, idle))
        with patch.object(arm.target, "gap_mm", return_value=0.):
            with self.assertRaises(ValueError):
                arm.move(start, delta, idle)
            self.assertEqual(arm.practice_sweeps(start, options, idle), [])
        with self.assertRaises(ValueError):
            arm.move(start, delta, idle)
        with self.assertRaises(ValueError):
            arm.practice_sweeps(start, [dict(delta=[0, 0, 0, 0, 0, 1])], idle)
        self.assertIs(arm.observe(), start)
        self.assertEqual(arm.arm.data.time, 0.)
        np.testing.assert_array_equal(arm.counts(), start["row"][0])

    def test_no_practice_evidence_for_physical_or_mismatched_input(self):
        sample = TreeRehearsal().observe()
        bad = dict(sample, measured_deg=[0.] * 6)
        with self.assertRaisesRegex(ValueError, "Mismatched"):
            TaskScene(physical=False).observe(bad)
        with self.assertRaises(ValueError):
            TaskScene(physical=False).observe(dict(sample, motion_permitted=True))
        with self.assertRaises(ValueError):
            TaskScene(physical=True).observe(sample)
        plan = CameraPlan(attended=False)
        plan.options(sample, self.fail, lambda: False, remaining=0, physical=True,
                     practice_sweeps=self.fail)
