import unittest
from unittest.mock import patch
from adapters.hardware import so101, so101_support as support
from sim.so101.serial_bus import Bus, _set_word


class SupportTests(unittest.TestCase):
    def setUp(self):
        self.bus = Bus(so101.reference())
        self.now = 0
        self.writes = []
        for image in self.bus.images.values():
            image[41] = 1
            _set_word(image, 42, 2040)
            _set_word(image, 46, 42)
            _set_word(image, 48, 80)
        for name, fn in (("clock", lambda: self.now), ("_packet", self.write),
                         ("so101_observe.collect", self.read)):
            target = patch("adapters.hardware.so101_support."+name, fn)
            target.start()
            self.addCleanup(target.stop)

    def read(self, port, arm):
        self.now += 7_000_000
        return {n: dict(so101.decode(bytes(self.bus.images[i])), received_ns=self.now)
                for i, n in enumerate(so101.JOINTS, 1)}

    def write(self, port, addr, value, n):
        self.writes.append((addr, value, n))
        image = self.bus.images[so101.JOINTS.index(n)+1]
        if addr == 42:
            _set_word(image, 42, value)
        image[40] = int(addr == 42)

    def test_rest_only(self):
        log = []
        support.check(None, log, True)
        self.assertEqual(self.writes[:6], [(42, 2047, n) for n in so101.JOINTS])
        self.assertEqual(self.writes[6:], [(40, 0, n) for n in reversed(so101.JOINTS)])
        self.assertTrue(any("stop" in s for s in log))

    def test_combined_elbow_return(self):
        log = []
        pose = support.check(None, log, True, "elbow_flex")
        self.assertEqual(pose["elbow_flex"], 2047)
        self.assertEqual(self.writes[6:10], [(42,v,"elbow_flex") for v in (2048,2049,2048,2047)])
        self.assertEqual(self.writes[10:], [(40,0,n) for n in reversed(so101.JOINTS)])

    def test_ambiguous_return_requires_fresh_verification(self):
        def lost(*args):
            self.write(*args)
            if len(self.writes) == 10:
                raise RuntimeError("Lost ACK")
        with patch.object(support, "_packet", lost), self.assertRaisesRegex(RuntimeError, "Lost ACK"):
            support.check(None, [], True, "shoulder_lift")
        self.assertEqual(len(self.writes), 16)

    def test_wrong_settings(self):
        self.bus.images[3][41] = 2
        with self.assertRaises(ValueError):
            support.check(None, [], True)
        self.assertFalse(self.writes)

    def test_lost_ack(self):
        def fail(*args):
            self.write(*args)
            if len(self.writes) == 3:
                raise RuntimeError("Lost ACK")
        with patch.object(support, "_packet", fail), self.assertRaisesRegex(RuntimeError, "Lost ACK"):
            support.check(None, [], True)
        self.assertEqual(self.writes[3:], [(40, 0, n) for n in reversed(so101.JOINTS[:3])])
