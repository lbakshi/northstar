import unittest

from adapters.hardware.so101_temperature import SECOND, transitions


def hold(t, elbow):
    return [t * SECOND, "hold", [[], [], [], [30, 30, elbow, 30, 30, 30]]]


class TemperatureReport(unittest.TestCase):
    def test_persistence(self):
        events = [hold(t, 71) for t in range(13)] + [hold(13, 59), hold(14, 30)]
        self.assertEqual(list(transitions(events)), [
            (0, 3, "pending", 0), (10 * SECOND, 3, "alarm", 10 * SECOND),
            (14 * SECOND, 3, "cleared", 13 * SECOND)])

    def test_missing_and_reset(self):
        events = [hold(t, 65) for t in range(13) if t != 6] + [hold(13, 30)]
        self.assertEqual([r[2] for r in transitions(events)],
                         ["pending", "coverage_lost", "pending", "transient"])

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

    def test_spike_holds_then_resumes(self):
        self.assertTrue(self.sample(0, 73))
        self.assertFalse(self.sample(500_000_000, 33))
        self.assertEqual([r["elbow"]["temperature_c"] for r in self.log], [73, 33])

    def test_exact_boundary(self):
        for t in range(11):
            self.assertTrue(self.sample(t * SECOND, 70 if t < 10 else 71))
        with self.assertRaisesRegex(RuntimeError, "sustained"):
            self.sample(10 * SECOND + 1, 71)

    def test_hardware_fault_immediate(self):
        with self.assertRaises(ValueError):
            self.sample(0, 72, fault=4)

    def test_gap_and_low(self):
        self.assertTrue(self.sample(0, 60))
        with self.assertRaisesRegex(RuntimeError, "coverage"):
            self.sample(SECOND + 1, 31)
        with self.assertRaises(ValueError):
            self.sample(SECOND + 2, 4)

    def test_bursts_weighted_by_time(self):
        for t in range(12):
            self.sample(t * SECOND, 140)
            self.sample(t * SECOND + 10000000, 39)
        self.assertAlmostEqual(self.gate.average[3], 40.01)

    def test_lower_sample_does_not_reset_average(self):
        for t in range(10):
            self.sample(t * SECOND, 40 if t == 5 else 80)
        with self.assertRaisesRegex(RuntimeError, "sustained"):
            self.sample(10 * SECOND, 39)
        self.assertEqual(self.gate.average[3], 76)
