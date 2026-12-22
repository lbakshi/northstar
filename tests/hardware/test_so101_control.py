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

    def test_stale_goals_electrical_configuration_and_limit_fail_before_any_write(self):
        for servo, address, value in ((2, 42, 1937), (3, 42, 1777), (6, 42, 2050),
                                      (1, 0, 2), (1, 40, 1), (2, 64, 1), (4, 65, 1),
                                      (5, 55, 0), (6, 44, 1), (6, 63, 47), (5, 69, 100),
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
