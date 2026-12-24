import unittest
from adapters.hardware import so101
from adapters.hardware.so101_control import Halt
from adapters.hardware.so101_support import prepare
from adapters.hardware.so101_supported_step import SupportedStep, monitor_rest, round_trip
from sim.so101.serial_bus import Bus, _set_word


class StepTests(unittest.TestCase):
    def setUp(self):
        self.arm = so101.reference()
        self.bus = Bus(self.arm)
        self.now = 0
        self.writes = []
        for image in self.bus.images.values():
            image[41] = 1
            _set_word(image, 48, 80)
        samples = [self.read() for _ in range(40)]
        self.hold = prepare(self.arm, samples, self.now)
        for image in self.bus.images.values():
            image[40] = 1
        for _ in range(25):
            self.hold.update(self.read(), self.now)

    def read(self):
        self.now += 10_000_000
        self.bus.sleep(.01)
        return {n: dict(so101.decode(bytes(self.bus.images[i])), received_ns=self.now)
                for i,n in enumerate(so101.JOINTS, 1)}

    def write(self, n, value):
        self.writes.append((n, value))
        _set_word(self.bus.images[self.arm["joints"][n]["id"]], 42, value)

    def test_supported_stop(self):
        for n in ("elbow_flex", "shoulder_lift"):
            self.setUp()
            step = SupportedStep(self.hold, n, 12, self.now)
            for _ in range(100):
                step.tick(self.read(), lambda: self.now, self.write)
                if self.hold.state == "stopped":
                    break
            self.assertEqual(step.evidence(self.now)["interrupted_joints"], [n])
            self.assertEqual({k for k,v in self.writes}, {n})
            self.assertTrue(all(i[40] for i in self.bus.images.values()))

    def test_lost_ack(self):
        step = SupportedStep(self.hold, "elbow_flex", 12, self.now)
        def lost(n, value):
            self.write(n, value)
            raise OSError("missed ACK")
        with self.assertRaises(OSError):
            for _ in range(5):
                step.tick(self.read(), lambda: self.now, lost)
        with self.assertRaises(Halt):
            step.tick(self.read(), lambda: self.now, self.write)
        self.assertEqual(len(self.writes), 1)

    def test_wrong_echo(self):
        step = SupportedStep(self.hold, "elbow_flex", 12, self.now)
        with self.assertRaises(Halt):
            for _ in range(10):
                step.tick(self.read(), lambda: self.now, lambda n, v: self.writes.append((n, v)))
        self.assertEqual(len(self.writes), 1)
        self.assertTrue(all(i[40] for i in self.bus.images.values()))

    def test_stall(self):
        self.bus.deadband_counts = 20
        step = SupportedStep(self.hold, "shoulder_lift", 12, self.now)
        with self.assertRaisesRegex(Halt, "deadline"):
            for _ in range(150):
                step.tick(self.read(), lambda: self.now, self.write)
        self.assertTrue(all(i[40] for i in self.bus.images.values()))
        self.assertFalse(monitor_rest([self.read() for _ in range(50)],
                                      self.hold.origin, self.hold.settings))

    def test_round_trip(self):
        self.bus.deadband_counts = 0
        log = []
        round_trip(self.hold, "elbow_flex", self.read, lambda: self.now, self.write, log)
        self.assertEqual(self.writes, [("elbow_flex", v) for v in (2048,2049,2048,2047)])
        self.assertEqual([event["position"] for event in log if "phase" in event], [2049,2047])

    def test_short_return_keeps_power(self):
        log = []
        with self.assertRaisesRegex(Halt, "verified origin"):
            round_trip(self.hold, "elbow_flex", self.read, lambda: self.now, self.write, log)
        self.assertTrue(all(i[40] for i in self.bus.images.values()))

    def test_stale(self):
        step = SupportedStep(self.hold, "shoulder_lift", 12, self.now)
        sample = self.read()
        self.now += 31_000_000
        with self.assertRaises(Halt):
            step.tick(sample, lambda: self.now, self.write)
        self.assertFalse(self.writes)

    def test_detect_displacement(self):
        samples = [self.read() for _ in range(45)]
        self.assertTrue(monitor_rest(samples, self.hold.origin, self.hold.settings))
        samples[10]["elbow_flex"]["position_counts"] += 1
        self.assertFalse(monitor_rest(samples, self.hold.origin, self.hold.settings))

    def test_recover_current_session(self):
        from adapters.hardware.so101_return import restore
        self.bus.deadband_counts = 5
        _set_word(self.bus.images[3], 42, 2049)
        _set_word(self.bus.images[3], 56, 2051)
        from unittest.mock import patch
        with patch("adapters.hardware.so101_return.so101_observe.collect", lambda *args: self.read()), \
             patch("adapters.hardware.so101_return._packet", lambda p,a,v,n: self.write(n,v)):
            restore(None, [], self.hold.origin, lambda: self.now)
        self.assertEqual(self.writes, [("elbow_flex",2048),("elbow_flex",2047)])

    def approach(self, load=0, counts=12, axis="elbow_flex"):
        from unittest.mock import patch
        from adapters.hardware.so101_return import advance
        def measured(*args):
            return {n:dict(v,load_raw=load) for n,v in self.read().items()}
        with patch("adapters.hardware.so101_return.measured", measured), \
             patch("adapters.hardware.so101_return._packet", lambda p,a,v,n: self.write(n,v)):
            return advance(None, [], self.hold.origin, axis, counts, lambda: self.now)

    def test_approach_rebases_after_settle(self):
        row = self.approach()
        self.assertEqual(row["elbow_flex"]["position_counts"], 2058)
        self.assertEqual(row["elbow_flex"]["goal_counts"], 2058)

    def test_long_approach(self):
        self.assertEqual(self.approach(counts=54)["elbow_flex"]["position_counts"],2100)
        with self.assertRaises(ValueError):
            self.approach(counts=91)

    def test_wrist_return(self):
        row = self.approach(counts=-90, axis="wrist_flex")
        self.assertEqual(row["wrist_flex"]["position_counts"],1958)

    def test_no_load_release(self):
        with self.assertRaisesRegex(RuntimeError, "unloaded"):
            self.approach(1)
        self.assertTrue(all(i[40] for i in self.bus.images.values()))

    def test_stalled_approach_unwinds(self):
        self.bus.deadband_counts = 10
        row = self.approach()
        self.assertEqual(row["elbow_flex"]["goal_counts"], 2047)
        self.assertEqual(row["elbow_flex"]["position_counts"], 2047)

    def test_approach_uses_shared_temperature_check(self):
        from adapters.hardware.so101_return import validate
        sample = self.read()
        for t in (46, 59, 60):
            sample["gripper"]["temperature_c"] = t
            if t < 60:
                validate(self.arm, sample, self.hold.origin, 2047, None, self.now)
            else:
                with self.assertRaises(ValueError):
                    validate(self.arm, sample, self.hold.origin, 2047, None, self.now)

    def test_coupled_drift_ends_approach(self):
        from adapters.hardware.so101_return import advance
        from unittest.mock import patch
        self.bus.deadband_counts = 3
        def measured(*args):
            if len(self.writes) == 4:
                _set_word(self.bus.images[2], 56, 2049)
            return {n:dict(v,load_raw=0) for n,v in self.read().items()}
        with patch("adapters.hardware.so101_return.measured", measured), \
             patch("adapters.hardware.so101_return._packet", lambda p,a,v,n: self.write(n,v)):
            row = advance(None, [], self.hold.origin, "elbow_flex", 18, lambda: self.now)
        self.assertEqual(max(v for n,v in self.writes if n=="elbow_flex"),2051)
        self.assertEqual(row["shoulder_lift"]["position_counts"],2049)
