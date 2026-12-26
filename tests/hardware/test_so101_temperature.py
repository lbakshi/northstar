import unittest

from adapters.hardware.so101_temperature import SECOND, transitions


def hold(t, elbow):
    return [t * SECOND, "hold", [[], [], [], [30, 30, elbow, 30, 30, 30]]]


class TemperatureReport(unittest.TestCase):
    def test_persistence(self):
        events = [hold(t, 71) for t in range(13)] + [hold(13, 59), hold(14, 30)]
        self.assertEqual(list(transitions(events)), [
            (0, 3, "pending", 0), (5 * SECOND, 3, "alarm", 5 * SECOND),
            (13 * SECOND, 3, "cleared", 12 * SECOND)])

    def test_missing_and_reset(self):
        events = [hold(t, 75) for t in range(13) if t != 6] + [hold(13, 30)]
        self.assertEqual([r[2] for r in transitions(events)],
                         ["pending", "alarm", "coverage_lost", "pending", "alarm", "cleared"])

    def test_stop_and_motion(self):
        events = [[0, "stop", "('elbow_flex', {'id': 3, 'temperature_c': 73})"],
                  [SECOND, "step", [], hold(1, 30)[2]]]
        self.assertEqual(list(transitions(events)), [
            (0, 3, "pending", 0), (SECOND, 3, "transient", 0)])


class LiveGate(unittest.TestCase):
    def setUp(self):
        from adapters.hardware.so101_temperature import TemperatureGate
        self.gate = TemperatureGate()
        self.log = []

    def sample(self, t, temperature, fault=0):
        row = dict(elbow=dict(id=3, temperature_c=temperature, fault=fault,
                              received_ns=t))
        return self.gate.pending(row, self.log.append)

    def test_spike_does_not_pause(self):
        self.assertFalse(self.sample(0, 73))
        self.assertFalse(self.sample(500_000_000, 33))
        self.assertEqual([r["elbow"]["temperature_c"] for r in self.log], [73, 33])

    def test_exact_boundary(self):
        for t in range(6):
            self.assertFalse(self.sample(t * SECOND, 70))
        for t in range(6, 11):
            self.assertFalse(self.sample(t * SECOND, 71))
        self.assertFalse(self.sample(11 * SECOND - 1, 71))
        with self.assertRaisesRegex(RuntimeError, "sustained"):
            self.sample(11 * SECOND, 71)

    def test_hardware_fault_immediate(self):
        with self.assertRaises(ValueError):
            self.sample(0, 72, fault=4)

    def test_gap_and_low(self):
        self.assertFalse(self.sample(0, 71))
        with self.assertRaisesRegex(RuntimeError, "coverage"):
            self.sample(SECOND + 1, 31)
        with self.assertRaises(ValueError):
            self.sample(SECOND + 2, 4)

    def test_threshold_resets_timer(self):
        for t in range(16):
            self.assertFalse(self.sample(t * SECOND, 70 if t % 5 == 4 else 76))
