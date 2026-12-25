"""Synthetic decisions only. No hardware, network, saved scenes or model calls."""
import json
import unittest
from unittest.mock import patch

from adapters.skydive import astra
from adapters.skydive.astra_guard import Guard
from adapters.skydive.astra_session import run_goal
from adapters.skydive.retreat_geometry import RetreatGeometry
from tests.simulation.test_astra_director import decision
from tests.simulation.test_framing_session import GOAL, PairedArm, STAMP


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.arm = PairedArm()
        self.guard = self.enterContext(Guard())
        self.decisions = []
        self.looks = []
        self.shadow_checks = []

    def exercise(self, observations, actions, *, attended=True, watch=True, steps=6):
        def inspect(goal, sample, cancelled):
            gap, full = observations[len(self.looks)]
            self.looks.append(sample["capture"])
            self.shadow_checks.append(sample["shadow_check"])
            if gap == "cancel":
                self.guard.closed.set()
                gap = 50
            strand = isinstance(gap, int)
            return dict(capture_ms=sample["capture"], hazard="separate" if strand else gap, tip=[], outline=[],
                        gap=gap if strand else 0, box=[30, 350, 100, 550] if strand else [],
                        target="full" if full else "partial", cropped=[] if full else ["left","top"])

        def model(prompt, image, cancelled):
            info = json.loads(prompt.splitlines()[-1])
            scene = info["observation"]["relative_spatial_summary"]["framing"]
            action = actions[len(self.decisions)]
            self.decisions.append(scene)
            delta = scene["options"][0]["delta"] if action == "move" else [0]*6
            return decision(prompt, action, delta)

        return run_goal(self.arm, GOAL, steps, self.guard, physical=True, public_result=True,
                        attended_framing=attended, watch_strand=watch, inspector=inspect,
                        model=model, mapper=lambda _: dict(status="first_view", tracked_features=0),
                        announce=lambda _: None)

    def test_recede_then_change_angle_and_require_full_view(self):
        result = self.exercise([(40,False),(60,False),(66,True)], ["move","move","done"])
        self.assertEqual((result.outcome, result.moves), ("done", 2))
        first, second, final = self.decisions
        self.assertEqual((first["phase"],second["phase"]), ("retreat","alternate"))
        self.assertEqual(final["options"], [])
        self.assertGreater(first["options"][0]["away_mm"], 0)
        self.assertEqual(len(set(self.looks)),3)
        self.assertEqual(self.shadow_checks, [False, False, False])
        self.assertTrue(all(m[5] == 0 for m in self.arm.moves))
        self.assertNotEqual(self.arm.moves[0],self.arm.moves[1])
        for option in second["options"]:
            self.assertGreater(option["away_mm"],0)
            self.assertEqual(option["clearance"], "unknown")
            self.assertIs(option["motion_permitted"],False)
            self.assertNotEqual(option["delta"], [-x for x in self.arm.moves[0]])

    def test_possible_contact_holds_even_when_attended(self):
        self.assertEqual(self.exercise([("contact",False)], []).outcome, "stopped")
        self.assertFalse(self.arm.moves)

    def test_lost_strand_does_not_turn_into_clearance(self):
        result = self.exercise([(40,False),("none",False)], ["move"])
        self.assertEqual((result.outcome,len(self.arm.moves)), ("stopped",1))

    def test_ambiguous_view_gets_only_one_stationary_recheck(self):
        result = self.exercise([("uncertain",False),("none",False)], [])
        self.assertEqual((result.moves, len(self.looks)),(0,2))
        self.assertGreater(self.looks[1],self.looks[0])
        self.assertEqual(self.shadow_checks, [False, True])
        self.assertFalse(self.arm.moves)

    def test_shadow_detail_cannot_override_contact_or_replace_a_post_move_check(self):
        result = self.exercise([("uncertain", False), ("contact", False)], [])
        self.assertEqual((result.outcome, result.moves), ("stopped", 0))
        self.assertEqual(self.shadow_checks, [False, True])
        self.assertFalse(self.arm.moves)

    def test_smaller_gap_prevents_second_move(self):
        result = self.exercise([(40,False),(30,False)], ["move"])
        self.assertEqual((result.outcome,len(self.arm.moves)), ("stopped",1))

    def test_unchanged_gap_cannot_support_alternate(self):
        result = self.exercise([(40,False),(40,False)], ["move"])
        self.assertEqual((result.outcome,len(self.arm.moves)), ("stopped",1))

    def test_shrinking_gap_during_replan_holds(self):
        result = self.exercise([(40,False),(30,False)], ["replan"])
        self.assertEqual((result.outcome,len(self.arm.moves)), ("stopped",0))

    def test_explicit_stop_and_unverified_done_are_final(self):
        for action in ("stop","done"):
            self.decisions.clear()
            self.looks.clear()
            self.assertEqual(self.exercise([(40,False)], [action]).outcome, "stopped")
            self.assertFalse(self.arm.moves)

    def test_cancellation_after_inspection_prevents_any_proposal(self):
        with self.assertRaises(InterruptedError):
            self.exercise([("cancel",False)], [])
        self.assertFalse(self.arm.moves)

    def test_unattended_or_unchecked_queue_cannot_initiate_retreat(self):
        result = self.exercise([(40,False)], [], attended=False, watch=False)
        self.assertEqual((result.outcome,len(self.arm.moves)), ("stopped",0))

    def test_watch_flag_cannot_approve_a_session(self):
        with patch("os.umask"), patch("sys.stderr"), patch.object(astra, "perform") as perform:
            with self.assertRaises(SystemExit):
                astra.main(["supervised","--issue","4","--watch-strand"])
        perform.assert_not_called()

    def test_new_approach_at_dispatch_vetoes_original_option(self):
        original = RetreatGeometry.assess
        def veto(screen, current, *args, **kwargs):
            if current["capture"] > STAMP + 120:
                return dict(approaches=True, away_mm=0., clearance="unknown")
            return original(screen, current, *args, **kwargs)
        with patch.object(RetreatGeometry, "assess", veto), self.assertRaisesRegex(
                ValueError, "Strand direction veto"):
            self.exercise([(40,False)], ["move"])
        self.assertFalse(self.arm.moves)

    def test_no_policy_can_require_more_than_the_original_budget(self):
        result = self.exercise([(40,False),(60,False)], ["move","stop"], steps=1)
        self.assertEqual((result.outcome, result.moves), ("stopped",1))
        self.assertEqual(self.decisions[-1]["options"], [])
