import unittest

from adapters.hardware.so101_temperature import SECOND, transitions


def hold(t, elbow):
    return [t * SECOND, "hold", [[], [], [], [30, 30, elbow, 30, 30, 30]]]


class TemperatureReport(unittest.TestCase):
    def test_persistence(self):
        events = [hold(t, 60) for t in range(13)] + [hold(13, 59)]
        self.assertEqual(list(transitions(events)), [
            (0, 3, "pending", 0), (11 * SECOND, 3, "alarm", 11 * SECOND),
            (13 * SECOND, 3, "cleared", 12 * SECOND)])

    def test_missing_and_reset(self):
        events = [hold(t, 65) for t in range(13) if t != 6] + [hold(13, 30)]
        self.assertEqual([r[2] for r in transitions(events)],
                         ["pending", "coverage_lost", "pending", "transient"])

    def test_stop_and_motion(self):
        events = [[0, "stop", "('elbow_flex', {'id': 3, 'temperature_c': 73})"],
                  [SECOND, "step", [], hold(1, 30)[2]]]
        self.assertEqual(list(transitions(events)), [
            (0, 3, "pending", 0), (SECOND, 3, "transient", 0)])
