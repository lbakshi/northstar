import unittest
from adapters.hardware.so101_takeover import snapshot, validate


class Handoff(unittest.TestCase):
    def setUp(self):
        self.events = [[i * 500000000, "hold", [[p] * 6 for p in (20, 23, 5, 30, 1)]]
                       for i in range(4)]
        self.row = {i: dict(position_counts=20, goal_counts=23, torque=1,
                            moving=0, speed_raw=0, temperature_c=30) for i in range(6)}

    def accept(self):
        return validate(lambda: self.row, lambda r, p: True, range(6),
                        snapshot(self.events, 2000000000))

    def test_preserve_lead(self):
        self.assertEqual(self.accept()[0]["goal_counts"], 23)

    def test_reject_changes(self):
        for key, value in zip(self.row[0], (21, 24, 0, 1, 1, 4)):
            old = self.row[0][key]
            self.row[0][key] = value
            self.assertRaises(ValueError, self.accept)
            self.row[0][key] = old

    def test_old_or_busy(self):
        self.assertRaises(ValueError, snapshot, self.events, 5000000000)
        self.events[-1][1] = "step"
        self.assertRaises(ValueError, self.accept)

    def test_transient_restarts_window(self):
        from adapters.hardware.so101_temperature import TemperatureGate
        gate = TemperatureGate()
        calls = []
        def read():
            calls.append(1)
            return {i: dict(v, id=i+1, fault=0, received_ns=len(calls)*10000000,
                            temperature_c=62 if i == 2 and len(calls) == 5 else 34)
                    for i, v in self.row.items()}

        def check(row, prev):
            return not gate.pending(row, lambda sample: None)

        validate(read, check, range(6), self.events[0][2][:2])
        self.assertEqual(len(calls), 45)
