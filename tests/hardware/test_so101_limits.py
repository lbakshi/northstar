import unittest
from adapters.hardware import so101, so101_limits
from test_so101 import registers


class C018(unittest.TestCase):
    def test_profile(self):
        arm = so101.reference()
        for i in range(1, 7):
            raw = registers(arm, i)
            row = so101.decode(raw)
            self.assertEqual(row["settings_sha256"], arm["settings_sha256"])
            limits = so101_limits.configured(raw)
            self.assertEqual(limits, so101_limits.Limits(40, 140, 70, 1000))
            limits.check_electrical(row)
            for field, value in (("fault", 1),
                                 ("voltage_decivolts", 39), ("voltage_decivolts", 141),
                                 ("torque_limit_raw", 1001)):
                self.assertRaises(ValueError, limits.check_electrical, dict(row, **{field: value}))

    def test_intersect(self):
        raw = registers(so101.reference(), 3)
        raw[13:18] = bytes([65, 130, 60, 44, 1])
        self.assertEqual(so101_limits.configured(raw), so101_limits.Limits(60, 130, 65, 300))
        raw[13:18] = bytes([80, 150, 30, 255, 7])
        self.assertEqual(so101_limits.configured(raw), so101_limits.Limits(40, 140, 70, 1000))
        self.assertRaises(ValueError, so101_limits.configured, raw[:40])

    def test_powered_read(self):
        from unittest.mock import patch
        from adapters.hardware.so101_return import measured
        arm = so101.reference()
        limits = {}
        with patch("adapters.hardware.so101_read.read_servo",
                   side_effect=lambda port, i: registers(arm, i)):
            rows = measured(None, arm, lambda: 42, limits=limits)
        self.assertEqual(list(limits), list(so101.JOINTS))
        for name, row in rows.items():
            limits[name].check_electrical(row)

    def test_bench_spike_and_sustained_heat(self):
        from adapters.hardware.so101_temperature import TemperatureGate
        raw = registers(so101.reference(), 3)
        limits = {"elbow": so101_limits.configured(raw)}
        gate = TemperatureGate()

        def sample(t, temperature, fault=0):
            row = dict(so101.decode(raw), received_ns=t, temperature_c=temperature, fault=fault)
            return so101_limits.pending(limits, {"elbow": row}, gate, lambda _: None)

        self.assertFalse(sample(0, 100))
        self.assertFalse(sample(10000000, 38))
        self.assertRaises(ValueError, sample, 20000000, 99, 4)
        for second in range(1, 6):
            self.assertFalse(sample(second * 1000000000, 99))
        self.assertRaises(RuntimeError, sample, 6000000000, 99)
