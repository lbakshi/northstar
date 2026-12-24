"""End-to-end planning checks. The moving arm and scorer have separate data."""
import math
import unittest
from unittest.mock import patch

from sim.so101.planning import Bench, Post, PROFILE, plan, run_scene
from sim.so101.planning.bench import Arm, model_for, rollout


SCENE = PROFILE["scenes"]["crossing"]
START, GOAL = SCENE["start_deg"], SCENE["goal_deg"]
POST = Post(**SCENE["posts"][0])


class ArmPlanningTests(unittest.TestCase):
    def test_forearm_crossing_is_rejected_despite_clear_ends(self):
        report = run_scene("crossing")
        self.assertEqual(report["reason"], "reached")
        self.assertFalse(report["motion_permitted"])
        self.assertIn(("lower_arm", "post-0"), report["direct_obstruction"]["pairs"])
        path = report["route_deg"]
        self.assertEqual((path[0], path[-1]), (tuple(START), tuple(GOAL)))
        self.assertGreater(len(path), 2)
        self.assertTrue(all(q[5] == 0 for q in path))
        for key in ("preflight", "execution"):
            result = report[key]
            self.assertEqual(result["contacts"], [])
            self.assertEqual(len(result["legs"]), len(path)-1)
            self.assertAlmostEqual(result["time_s"], result["steps"] * .002)
            self.assertGreater(result["steps"], 0)
            for goal, leg in zip(path[1:], result["legs"], strict=True):
                for requested, measured in zip(goal, leg["measured_deg"], strict=True):
                    self.assertLessEqual(abs(requested - measured), .25)

    def test_empty_bench_takes_the_direct_path(self):
        report = run_scene("direct", max_nodes=0)
        self.assertEqual(report["reason"], "reached")
        self.assertIsNone(report["direct_obstruction"])
        self.assertEqual(len(report["route_deg"]), 2)

    def test_margin_blocks_a_near_miss_without_inventing_physical_contact(self):
        post = Post(205, 45, 12, 260)
        self.assertEqual(plan([0]*6, GOAL, [post])["reason"], "blocked_start")
        self.assertFalse(Arm(model=model_for([post])).observe()["contacts"])

    def test_no_execution_on_blocked_endpoint_or_no_search(self):
        for report, reason in [
            (run_scene("blocked"), "blocked_goal"),
            (plan([0]*6, GOAL, [POST]), "blocked_start"),
            (run_scene("crossing", max_nodes=0), "search_exhausted"),
        ]:
            self.assertEqual(report["reason"], reason)
            self.assertFalse(report["route_deg"])
            self.assertIsNone(report["execution"])
            self.assertIsNone(report["preflight"])

    def test_model_includes_table_and_self_collisions(self):
        for goal, pair in [
            ([0, 65, 0, 0, 0, 0], ("bench", "gripper")),
            ([0, 0, 85, 70, 0, 0], ("gripper", "shoulder")),
        ]:
            report = plan(START, goal, [])
            self.assertEqual(report["reason"], "blocked_goal")
            self.assertIn(pair, report["obstruction"]["pairs"])

    def test_invalid_inputs_are_not_clipped(self):
        for goal in [[102]+[0]*5, [0]*5, [math.nan]*6, [False]*6]:
            with self.assertRaises(ValueError):
                plan(START, goal, [])
        for post in [(0, 0, -1, 2), (math.inf, 0, 1, 2)]:
            with self.assertRaises(ValueError):
                Post(*post)
        with self.assertRaisesRegex(ValueError, "base"):
            Bench([Post(0, 0, 20, 120)])

    def test_hidden_obstacle_stops_execution_on_first_contact(self):
        result = rollout(model_for([POST]), [START, GOAL])
        self.assertEqual(result["reason"], "contact")
        self.assertIn(("lower_arm", "post-0"), result["contacts"])
        self.assertFalse(result["legs"])
        self.assertLess(result["time_s"], 1.7)

    def test_repeated_time_and_tracking_miss_fail_preflight(self):
        def stale(arm, goal, observer):
            observer("ramp")

        def missed(arm, goal, observer):
            arm.data.time += .002
            observer("ramp")

        for stub, reason in [(stale, "stale_feedback"), (missed, "missed_waypoint")]:
            with patch.object(Arm, "move", stub):
                report = run_scene("direct")
            self.assertEqual(report["reason"], "preflight_failed")
            self.assertEqual(report["preflight"]["reason"], reason)
            self.assertFalse(report["route_deg"])
            self.assertIsNone(report["execution"])
