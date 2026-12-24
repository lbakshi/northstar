"""Exercise the supervisor on wire-format packets, including failures after enable."""

from itertools import product
from unittest import TestCase

from adapters.hardware import so101, so101_control as control
from interfaces.commands.so101 import Request
from sim.so101.serial_bus import Bus


def word(image, index, value):
    image[index:index + 2] = value.to_bytes(2, "little")


def writes(bus):
    return [(p[2], p[5], int.from_bytes(p[6:-1], "little")) for p in bus.packets if p[4] == 3]


class Inject(Bus):
    """A fault can land between a successful device write and the host ACK."""

    def __init__(self, arm, trigger, damage):
        super().__init__(arm)
        self.trigger, self.damage = trigger, damage
        self.fired = False

    def write(self, packet):
        n = super().write(packet)
        if not self.fired and self.trigger(self, packet):
            self.fired = True
            self.damage(self)
        return n


def enabling(_, packet):
    return packet[4:7] == bytes((3, 40, 1))


def advancing(_, packet):
    return packet[4:6] == bytes((3, 42))


def releasing(_, packet):
    return packet[4:7] == bytes((3, 40, 0))


class ControlTests(TestCase):
    def setUp(self):
        self.arm = so101.reference()

    def drive(self, bus, *, joint="gripper", action="return", delta=1.5,
              approve=lambda _: True, cancelled=lambda: False):
        request = Request(joint, action, delta)
        record = control.capture(self.arm, request, simulation=True)
        session = control.Session(bus, self.arm, request, record, now=bus.now,
                                  sleep=bus.sleep, cancelled=cancelled)
        result = session.run(approve)
        count = len(bus.packets)
        with self.assertRaises(ValueError):
            session.run(approve)
        self.assertEqual(len(bus.packets), count)
        self.assertTrue(result["simulation"])
        self.assertFalse(result["motion_permitted"])
        return result

    def test_both_directions_lag_and_deadband(self):
        for joint, action, delta, latency, deadband in product(
                ("gripper", "wrist_roll"), ("step", "return", "stop-test"), (-2, -1, 1, 2),
                (.001, .0039), (0, 1, 2)):
            with self.subTest(joint=joint, action=action, delta=delta, latency=latency, deadband=deadband):
                bus = Bus(self.arm, latency_s=latency, deadband_counts=deadband)
                result = self.drive(bus, joint=joint, action=action, delta=delta)
                self.assertEqual(result["outcome"], "complete", result["issues"])
                self.assertEqual(result["release"], "verified-off")
                servo = self.arm["joints"][joint]["id"]
                sent = writes(bus)
                self.assertEqual({s for s, _, _ in sent}, {servo})
                self.assertEqual(sent[:4], [(servo, 48, 80), (servo, 46, 42),
                                            (servo, 41, 1), (servo, 40, 1)])
                self.assertEqual(sent[-1], (servo, 40, 0))
                self.assertTrue(all(a == 42 for _, a, _ in sent[4:-1]))
                goals = [g for _, a, g in sent if a == 42]
                origin, target = result["start_counts"], result["target_counts"]
                self.assertTrue(all(min(origin, target) <= g <= max(origin, target) for g in goals))
                self.assertLessEqual(max(abs(a - b) for a, b in zip(goals, goals[1:])), 2)
                self.assertTrue(all(im[40] == 0 for im in bus.images.values()))
                out = result["endpoints"][0]
                if action == "stop-test":
                    self.assertNotIn(target, goals)
                    self.assertGreater(abs(out["measured_counts"] - origin), 2)
                    self.assertLessEqual(result["stop_excursion_counts"], 2)
                    self.assertGreaterEqual(result["stop_confirmed_s"] - result["stop_requested_s"], .2)
                    self.assertFalse(any("address" in e for e in result["trace"] if e["phase"] == "stop"))
                else:
                    self.assertEqual(out["goal_counts"], target)
                    self.assertLessEqual(abs(out["measured_counts"] - target), 2)
                    self.assertEqual(goals[-1], origin if action == "return" else target)
                if action == "return":
                    self.assertEqual(len(result["endpoints"]), 2)
                    self.assertLessEqual(abs(result["displacement_counts"]), 2)

    def test_ack_bytes_and_address_guard(self):
        bus = Bus(self.arm)
        for servo in range(1, 5):
            for address, value in ((40, 1), (42, 2047), (48, 80)):
                with self.assertRaises(ValueError):
                    control._write(bus, servo, address, value)
        for args in [(1, 40, 1), (254, 40, 0), (6, 40, 128), (5, 40, True),
                     (6, 31, 0), (6, 46, 0), (5, 48, 81), (6, 42, 4096)]:
            with self.assertRaises(ValueError):
                control._write(bus, *args)
        self.assertFalse(bus.packets)
        control._write(bus, 6, 48, 80)
        self.assertEqual(bus.packets, [bytes.fromhex("ff ff 06 05 03 30 50 00 71")])

    def test_no_consent_or_changed_pose_during_prompt_means_no_write(self):
        for approval in (False, None, 1, "YES", "shift"):
            bus = Bus(self.arm)

            def consent(_):
                bus.sleep(5)
                if approval == "shift":
                    word(bus.images[6], 56, 2048)
                    return True
                return approval

            result = self.drive(bus, approve=consent)
            self.assertNotEqual(result["outcome"], "complete")
            self.assertEqual(result["release"], "untouched")
            self.assertFalse(writes(bus))

    def test_unset_goals_do_not_authorize_ordinary_enable(self):
        for servo in (1, 5, 6):
            bus = Bus(self.arm)
            word(bus.images[servo], 42, 0)
            result = self.drive(bus, approve=lambda _: self.fail("Unexpected approval prompt"))
            self.assertEqual(result["reason"], "preflight")
            self.assertIn("unset", result["issues"][0])
            self.assertFalse(writes(bus))

    def test_cold_observation_gets_all_six_without_enabling(self):
        bus = Bus(self.arm)
        for image in bus.images.values():
            word(image, 42, 0)
        observation = so101.capture(bus, self.arm)
        self.assertEqual(observation["issues"], [])
        self.assertEqual([p[2] for p in bus.packets], list(range(1, 7)) * 3)
        self.assertTrue(all(p[4] == 2 for p in bus.packets))
        pose = so101.summarize(observation, self.arm)
        self.assertEqual(pose["review"]["unset_goals"], list(so101.JOINTS))
        self.assertFalse(pose["motion_permitted"])
        self.assertEqual(self.drive(bus)["reason"], "preflight")
        self.assertFalse(writes(bus))

    def test_gripper_waits_for_fresh_rest_before_each_change(self):
        for sign in (-1, 1):
            bus = Bus(self.arm, latency_s=.001)
            # A valid, slightly displaced RAM goal must not produce a first
            # correction in the opposite direction.
            word(bus.images[6], 42, 2047 + sign)
            result = self.drive(bus, action="step", delta=sign * 2)
            self.assertEqual(result["outcome"], "complete", result["issues"])
            previous = 2047 + sign
            for event in result["trace"]:
                if event.get("joint") == "gripper":
                    last = event["reading"]
                if event.get("address") == 42:
                    self.assertFalse(last["speed_raw"] or last["moving"])
                    self.assertGreater(sign * (event["value"] - previous), 0)
                    previous = event["value"]
            self.assertEqual(previous, result["target_counts"])

    def test_gripper_catches_up_or_fails_without_advancing_a_frozen_target(self):
        class Delayed(Bus):
            # Hide progress and busy flags during a brief or sustained stall.
            def _advance(self, seconds):
                image = self.images[6]
                if image[40] and int.from_bytes(image[42:44], "little") >= 2050:
                    if self.resume is None:
                        self.resume = self.now() + delay
                    if self.now() < self.resume:
                        self._time += seconds
                        return
                super()._advance(seconds)

        for delay in (.060, 1.0):
            bus = Delayed(self.arm, deadband_counts=2)
            bus.resume = None
            result = self.drive(bus, action="step")
            self.assertTrue(any(e.get("wait_for_feedback") for e in result["trace"]))
            self.assertEqual(result["release"], "verified-off")
            if delay < .100:
                self.assertEqual(result["outcome"], "complete", result["issues"])
            else:
                self.assertEqual(result["reason"], "tracking")
                self.assertIn("100 ms", result["issues"][0])
                self.assertEqual(result["release_gap_counts"], 3)
                self.assertEqual(max(g for _, a, g in writes(bus) if a == 42), 2050)
                self.assertFalse(result["endpoints"])

    def test_either_busy_signal_alone_blocks_new_gripper_goals(self):
        for index in (58, 66):
            class Busy(Bus):
                def write(self, packet):
                    size = super().write(packet)
                    if packet[2] == 6 and packet[4] == 2 and self.images[6][40]:
                        if self.images[6][42:44] != (2047).to_bytes(2, "little"):
                            self._reply[5 + index] = 1
                            self._reply[-1] = (~sum(self._reply[2:-1])) & 255
                    return size

            bus = Busy(self.arm)
            result = self.drive(bus, action="step")
            self.assertEqual(result["reason"], "tracking")
            self.assertIn("No verified rest", result["issues"][0])
            self.assertEqual([g for _, a, g in writes(bus) if a == 42], [2048])
            self.assertEqual(result["release"], "verified-off")

    def test_release_failure_does_not_erase_the_tracking_stop(self):
        bus = Inject(self.arm, releasing, lambda b: b._reply.clear())
        bus.deadband_counts = 80
        result = self.drive(bus)
        self.assertEqual(result["first_failure"], "tracking")
        self.assertEqual(result["reason"], "release")
        self.assertEqual(result["release"], "unconfirmed")
        self.assertIn("100 ms", result["issues"][0])
        self.assertIn("Release unconfirmed", result["issues"][-1])
        self.assertEqual(writes(bus).count((6, 40, 0)), 1)

    def test_stale_goals_electrical_configuration_and_limit_fail_before_any_write(self):
        for servo, address, value in ((2, 42, 1937), (3, 42, 1777), (6, 42, 2050),
                                      (1, 0, 2), (1, 40, 1), (2, 64, 1), (4, 65, 1),
                                      (5, 55, 0), (6, 44, 1), (6, 63, 60), (5, 69, 100),
                                      (5, 62, 99), (6, 5, 5), (6, 34, 111)):
            with self.subTest(servo=servo, register=address):
                bus = Bus(self.arm)
                if address == 42:
                    word(bus.images[servo], address, value)
                else:
                    bus.images[servo][address] = value
                result = self.drive(bus)
                self.assertEqual(result["reason"], "preflight")
                self.assertFalse(writes(bus))
        bus = Bus(self.arm)
        for address in (42, 56):
            word(bus.images[6], address, self.arm["joints"]["gripper"]["range_max"] - 19)
        self.assertEqual(self.drive(bus)["reason"], "preflight")
        self.assertFalse(writes(bus))

    def test_settings_must_read_back_before_enable(self):
        bus = Inject(self.arm, lambda _, p: p[4:6] == bytes((3, 48)),
                     lambda b: word(b.images[6], 48, 120))
        self.assertEqual(self.drive(bus)["outcome"], "failed")
        self.assertEqual(writes(bus), [(6, 48, 80), (6, 40, 0)])

    def test_damaged_or_lost_enable_ack_still_attempts_only_off(self):
        for damage in (lambda b: b._reply.clear(), lambda b: b._reply.__setitem__(2, 5),
                       lambda b: b._reply.__setitem__(-1, 0), lambda b: b._reply.extend(b"extra"),
                       lambda b: b.sleep(.04)):
            bus = Inject(self.arm, enabling, damage)
            result = self.drive(bus)
            self.assertEqual(result["outcome"], "failed")
            self.assertEqual(writes(bus)[3:], [(6, 40, 1), (6, 40, 0)])
            self.assertFalse(result["endpoints"])
            self.assertEqual(bus.images[6][40], 0)
            if bus.in_waiting:
                self.assertEqual(result["release"], "unconfirmed")

    def test_operator_stop_never_completes_leg_or_resumes(self):
        bus = Bus(self.arm)
        result = self.drive(bus, cancelled=lambda: bus.images[6][56:58] != bytes.fromhex("ff 07"))
        self.assertEqual(result["outcome"], "stopped")
        self.assertEqual(result["reason"], "cancelled")
        self.assertEqual(writes(bus)[-1], (6, 40, 0))
        self.assertFalse(result["endpoints"])
        self.assertEqual(result["release"], "verified-off")

    def test_raw_speed_signs_drift_and_feedback_fault_latch(self):
        for servo, index, value in ((6, 58, 200), (6, 58, 0x80c8), (5, 56, 2049), (6, 65, 1),
                                    (6, 69, 122), (6, 40, 0), (6, 42, 2100), (6, 56, 2053)):
            with self.subTest(index=index, value=value):
                def damage(b):
                    word(b.images[servo], index, value)
                bus = Inject(self.arm, advancing, damage)
                if index == 58:
                    # The simulator computes speed at each packet. Fault the actual reply.
                    def corrupt(b):
                        word(b._reply, 5 + index, value)
                        b._reply[-1] = (~sum(b._reply[2:-1])) & 255
                    bus = Inject(self.arm,
                                 lambda b, p: p[2] == 6 and p[4] == 2 and b.images[6][40], corrupt)
                result = self.drive(bus)
                self.assertTrue(bus.fired)
                self.assertEqual(result["outcome"], "failed")
                self.assertLessEqual(sum(a == 42 for _, a, _ in writes(bus)), 1)
                self.assertEqual(writes(bus)[-1], (6, 40, 0))
                self.assertFalse(result["endpoints"])

    def test_frozen_position_and_slow_bus_do_not_advance(self):
        bus = Bus(self.arm, deadband_counts=80)
        result = self.drive(bus)
        self.assertEqual(result["outcome"], "failed")
        self.assertLessEqual(max(g for _, a, g in writes(bus) if a == 42) - 2047, control.MAX_LAG)
        bus = Bus(self.arm, latency_s=.006)
        self.assertEqual(self.drive(bus)["reason"], "timeout")
        self.assertFalse(writes(bus))

    def test_fragment_deadline_includes_entire_reply(self):
        class Fragmented(Bus):
            def read(self, count):
                self.sleep(.003)
                return super().read(1)
        bus = Fragmented(self.arm)
        self.assertEqual(self.drive(bus)["reason"], "timeout")
        self.assertLess(bus.now(), .020)
        self.assertFalse(writes(bus))

    def test_unconfirmed_release_overrides_a_settled_endpoint(self):
        for damage in (lambda b: b._reply.clear(), lambda b: b.images[6].__setitem__(40, 1)):
            bus = Inject(self.arm, releasing, damage)
            result = self.drive(bus)
            self.assertEqual(len(result["endpoints"]), 2)
            self.assertEqual((result["outcome"], result["reason"], result["release"]),
                             ("failed", "release", "unconfirmed"))
            self.assertEqual(writes(bus).count((6, 40, 0)), 1)
