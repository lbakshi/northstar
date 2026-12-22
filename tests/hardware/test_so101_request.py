"""Only a small, relative, unloaded goal crosses the Astra boundary."""

from unittest import TestCase

from interfaces.commands.so101 import Request


class RequestTests(TestCase):
    def test_degrees_are_relative_and_round_inward(self):
        step = Request.parse(dict(op="request_step", joint="wrist_roll", delta_deg=-2))
        self.assertEqual(step.offset_counts(4096), -22)
        test = Request.parse(dict(op="stop_test", joint="gripper", delta_deg=1))
        self.assertEqual((test.action, test.offset_counts(4096)), ("stop-test", 11))
        move = Request.parse(dict(op="request_position", joint="gripper", offset_deg=1.5,
                                  return_to_start=True))
        self.assertEqual((move.action, move.offset_counts(4096)), ("return", 17))

    def test_refuse_driver_fields_replay_unsafe_joints_and_bad_numbers(self):
        valid = dict(op="request_step", joint="gripper", delta_deg=1)
        for edit in (dict(op="write"), dict(approve=True), dict(port="usb"), dict(goal_counts=2047),
                     dict(joint="elbow_flex"), dict(joint="wrist_flex"), dict(joint=[]),
                     dict(session="old"), dict(steps=[valid]), dict(return_to_start=True)):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                Request.parse(valid | edit)
        for value in (None, -2.1, 0, 0.9, 3, True, "1", float("nan"), float("inf"), 10**500):
            with self.subTest(value=value), self.assertRaises(ValueError):
                Request.parse(valid | dict(delta_deg=value))
        with self.assertRaises(ValueError):
            Request.parse(dict(op="request_position", joint="gripper", offset_deg=1,
                               return_to_start=1))
