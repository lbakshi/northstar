"""A clock, a six-joint profile and packets only. No simulator state."""
from dataclasses import replace
import json
from pathlib import Path
import unittest

from sim.so101.safety.controller import Controller, Frame, ACCEL, RATE, MAX_AGE

PROFILE = json.loads((Path(__file__).parents[2] / "sim/so101/twin/bench-v1.json").read_text())
LIMITS = ((-80., 80.),) * 6
COUNTS = (2047,) * 6
GOALS = (0., 0., -5., 0., 0., 47.)


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.c = Controller(lambda: self.now, "run", PROFILE, LIMITS)

    def frame(self, **changes):
        f = Frame(PROFILE["arm_id"], "run", PROFILE["version"], self.now // 10,
                  self.now - 4, self.now, COUNTS, GOALS, True, (False,) * 6)
        return replace(f, **changes)

    def advance(self, ms, **changes):
        for _ in range(ms // 2):
            self.now += 2
            self.c.tick(self.frame(**changes) if self.now % 10 == 0 else None)

    def ready(self):
        self.advance(320)
        self.assertTrue(self.c.authorize())

    def step(self, key="a", **changes):
        data = self.c.command({"op": "observe"})
        req = dict(op="request_step", session="run", seq=data["frame"]["seq"],
                   joint="wrist_roll", request_id=key, delta_deg=2)
        return {**req, **changes}

    def test_requires_stable_feedback_operator_and_fresh_restart(self):
        self.assertFalse(self.c.authorize())
        self.advance(300)
        self.assertFalse(self.c.authorize())
        self.advance(20)
        self.assertEqual(self.c.command(self.step())["error"], "locked")
        self.assertTrue(self.c.authorize())
        self.assertTrue(self.c.command(self.step())["ok"])
        self.c.command({"op": "stop"})
        self.assertFalse(self.c.authorize())
        self.advance(400)
        self.assertEqual(self.c.hold, "measured")
        self.assertEqual(self.c.command(self.step("b"))["error"], "latched")
        self.assertTrue(self.c.authorize())
        self.assertIsNone(self.c.move)
        self.assertFalse(self.c.command(self.step())["ok"])
        self.assertTrue(self.c.command(self.step("c"))["ok"])

    def test_invalid_limits_or_invalid_start_never_authorize(self):
        for limits in [LIMITS[:-1], ((0, 0),)*6, ((float("nan"), 1.),)*6]:
            with self.assertRaises(ValueError):
                Controller(lambda: 1, "a", PROFILE, limits)
        for change in (dict(counts=COUNTS[:-1]), dict(counts=(True,)+COUNTS[1:]),
                       dict(counts=(0,)+COUNTS[1:]), dict(arm_id="wrong"),
                       dict(session="old"), dict(profile="old"), dict(powered=None),
                       dict(faults=(False,)*5), dict(goals_deg=(1.,)+GOALS[1:]),
                       dict(received_ms=1e5), dict(acquired_ms=-1)):
            with self.subTest(change=change):
                self.setUp()
                self.advance(400, **change)
                self.assertFalse(self.c.authorize())
                self.assertEqual(self.c.state, "latched")
                self.assertIsNone(self.c.output)

    def test_strict_request_contract_and_no_motion_queue(self):
        self.ready()
        req = self.step()
        for changes in ({"op": "reset"}, {"goals": GOALS}, {"power": True}, {"clear": True},
                        {"joint": "gripper"}, {"session": "other"}, {"seq": True},
                        {"seq": 1}, {"request_id": " "}, {"request_id": []},
                        *({"delta_deg": x} for x in (True, None, 0, 2.01, -3., float("nan"),
                                                     float("inf"), 10**500, "1", [1]))):
            with self.subTest(changes=changes):
                self.assertFalse(self.c.command({**req, **changes})["ok"])
                self.assertIsNone(self.c.move)
                self.assertEqual(self.c.output, GOALS)
        self.assertTrue(self.c.command(req)["ok"])
        self.assertEqual(self.c.command(req)["error"], "request_id")
        self.assertEqual(self.c.command(self.step("other"))["error"], "moving")
        self.assertEqual(self.c.accepted, 1)

    def test_expired_token_never_blocks_stop(self):
        self.ready()
        req = self.step()
        self.advance(40)
        self.assertEqual(self.c.command(req)["error"], "observation")
        self.c.command(self.step("new"))
        self.now += MAX_AGE + 2
        self.assertTrue(self.c.command({"op": "stop"})["ok"])
        self.assertIsNone(self.c.command({"op": "observe"})["frame"])
        self.assertIsNone(self.c.move)
        self.assertEqual(self.c.hold, "unknown")

    def test_watchdog_never_uses_stale_feedback_or_regressed_time(self):
        self.ready()
        self.c.command(self.step())
        self.now += 26
        self.assertIsNotNone(self.c.tick())
        self.now += 2
        self.assertIsNone(self.c.tick())
        self.assertEqual(self.c.reason, "feedback_timeout")
        self.now -= 2
        with self.assertRaises(ValueError):
            self.c.tick()

    def test_bounds_also_apply_to_settling_and_to_nonmoving_joints(self):
        self.ready()
        self.c.command(self.step(delta_deg=.1))
        for _ in range(30):
            self.advance(10, goals_deg=self.c.output)
            self.c.command({"op": "observe"})
        self.assertEqual(self.c.state, "settling")
        self.advance(10, counts=COUNTS[:5]+(2090,))
        self.assertEqual(self.c.reason, "velocity")
        self.assertEqual(self.c.result["outcome"], "cancelled")

    def test_closed_loop_ramp_and_braking_respect_command_limits(self):
        for stop_at in (100, 250, 540, None):
            self.setUp()
            self.ready()
            self.c.command(self.step())
            previous, rate = GOALS, 0.
            for ms in range(2, 1002, 2):
                if ms == stop_at:
                    self.c.command({"op": "stop"})
                if ms % 100 == 0:
                    self.c.command({"op": "observe"})
                self.now += 2
                counts = list(COUNTS)
                counts[4] += round(previous[4] * 4096/360)
                f = self.frame(counts=tuple(counts), goals_deg=previous,
                               acquired_ms=self.now-2) if ms % 10 == 0 else None
                goal = self.c.tick(f)
                self.assertIsNotNone(goal, self.c.reason)
                v = (goal[4]-previous[4])/.002
                self.assertLessEqual(abs(v), RATE)
                self.assertLessEqual(abs(v-rate)/.002, ACCEL+1e-6)
                self.assertLessEqual(goal[4], 2.)
                previous, rate = goal, v
            if stop_at:
                self.assertEqual(self.c.hold, "measured")
                self.assertEqual(self.c.state, "latched")
            else:
                self.assertEqual(self.c.result["outcome"], "completed")

    def test_sustained_excess_speed_cannot_hide_in_single_tick_rounding(self):
        self.ready()
        self.c.command(self.step())
        # Each frame alone is below the jump guard. Accumulated wrist drift
        # breaches the 100 ms speed guard before tracking could catch it.
        for n in range(1, 31):
            self.now += 10
            if n <= 20:
                wrist = round(self.c.output[4] * 4096/360)
            else:
                wrist += 1
            self.c.tick(self.frame(counts=(*COUNTS[:4], 2047+wrist, COUNTS[5]),
                                   goals_deg=self.c.output))
            if n == 20:
                self.c.command({"op": "observe"})
            if self.c.reason:
                break
        self.assertGreater(n, 20)
        self.assertEqual(self.c.reason, "velocity")
