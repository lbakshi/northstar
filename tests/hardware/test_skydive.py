import unittest
from unittest.mock import patch

from adapters.hardware import so101_skydive as sky
from sim.so101.serial_bus import Bus, _set_word


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.writes = []
        self.pilot = sky.Pilot(self.write)
        self.bus = Bus(self.pilot.arm)
        self.now = 0
        for image in self.bus.images.values():
            image[40] = image[41] = 1
            _set_word(image,48,80)
        mock = patch.object(sky,'clock',lambda:self.now)
        mock.start()
        self.addCleanup(mock.stop)

    def write(self,name,value):
        self.writes.append((name,value))
        image = self.bus.images[sky.NAMES.index(name)+1]
        image[40] = 1
        _set_word(image,42,value)
        _set_word(image,56,value)

    def tick(self,request=None,permit=True):
        self.now += 10_000_000
        row, limits = {}, {}
        for name,image in zip(sky.NAMES,self.bus.images.values()):
            row[name] = dict(sky.so101.decode(bytes(image)), received_ns=self.now,load_raw=0)
            limits[name] = sky.so101_limits.configured(image)
        self.pilot.tick(row,limits,self.now,request,lambda:permit)

    def ready(self):
        for _ in range(55):
            self.tick()
        self.assertEqual(self.writes,[])
        return dict(generation=self.pilot.generation, action='move', delta=[2,-1,0,0,0,0],
                    pose=[2047]*6,goals=[2047]*6)

    def test_coordinated(self):
        request = self.ready()
        self.tick(request)
        for _ in range(60):
            self.tick()
        self.assertEqual(self.pilot.state,'Holding')
        self.assertEqual(self.pilot.goals,[2049,2046,2047,2047,2047,2047])
        self.assertEqual(len(self.writes),3)
        with self.assertRaises(ValueError):
            self.tick(request)

    def test_engage(self):
        for image in self.bus.images.values():
            image[40] = 0
        request = self.ready()
        self.assertEqual(self.pilot.state,'Passive')
        self.tick(dict(request,action='engage'))
        for _ in range(70):
            self.tick()
        self.assertEqual(self.pilot.state,'Holding')
        self.assertEqual(self.writes,list(zip(sky.NAMES,[2047]*6)))

    def test_disconnect(self):
        self.tick(self.ready())
        with self.assertRaises(ValueError):
            self.tick(permit=False)
        self.assertFalse(self.writes)

    def test_changed_goal(self):
        request = self.ready()
        _set_word(self.bus.images[2],42,2046)
        with self.assertRaises(ValueError):
            self.tick(request)
        self.assertFalse(self.writes)

    def test_heat(self):
        self.tick(self.ready())
        self.bus.images[2][63] = 61
        for _ in range(20):
            self.tick()
        self.assertFalse(self.writes)

    def test_stop(self):
        self.tick(self.ready())
        self.pilot.stop('pilot stop')
        for _ in range(20):
            self.tick()
        self.assertFalse(self.writes)

    def test_excess(self):
        with self.assertRaises(ValueError):
            self.tick(dict(self.ready(),delta=[21]*6))
        self.assertFalse(self.writes)
