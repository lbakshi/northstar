"""Synthetic radio feedback only. No serial access."""
import threading
import unittest
from unittest.mock import patch

from adapters.hardware import ranger_bench as rb
from adapters.skydive import bench


def sample(channels=None, **changes):
    rx = dict(armed=False, arming_disable_mask=65536, input_channels=rb.PROFILE["inputs"],
              switch_ranges={"arm": rb.PROFILE["arm"]}, serial_protocol="CRSF",
              channels_us=channels)
    rx.update(changes)
    return dict(receiver=rx, detected_cells=0, reported_v=.68)


class TestSwarm(unittest.TestCase):
    def test_fixed_low_channels(self):
        for action in [None, *rb.ACTIONS]:
            frame = rb.packet(action)
            self.assertEqual(frame[:3], bytes([238, 24, 22]))
            self.assertEqual(rb.ranger.crc8(frame[2:-1]), frame[-1])
            bits = int.from_bytes(frame[3:-1], "little")
            values = [(bits >> (11*i)) & 2047 for i in range(16)]
            self.assertEqual(values[2], 172)
            self.assertEqual(values[4:], [172] * 12)
            if action:
                self.assertEqual(values[rb.PROFILE["inputs"][action[:-1]]-1],
                                 1120 if action.endswith("+") else 864)
        for action in ["arm", "throttle+", "bind"]:
            with self.assertRaises(KeyError):
                rb.packet(action)

    def test_interlocks(self):
        for reading in [sample(armed=True), sample(armed=None), sample(arming_disable_mask=0),
                        sample(input_channels={}), sample(switch_ranges={"arm":[]}),
                        dict(sample(), detected_cells=1), dict(sample(), reported_v=4)]:
            with self.assertRaises(ValueError):
                rb.checked(lambda: reading)

    @patch.object(rb, "transmit")
    def test_confirmation_and_return(self, tx):
        center = [1500,1500,1500,988,1000]
        yaw = [1500,1500,1420,988,1000]
        rows = iter([None]+[center]*4+[yaw]*4+[center]*4)
        result = rb.exercise(lambda:sample(next(rows)), 3, "yaw-", threading.Event())
        self.assertIn("1420",result)
        self.assertEqual(tx.call_args.args[1],rb.packet())

    @patch.object(rb, "transmit")
    def test_cancel_and_loss(self, tx):
        for cancel in [True, False]:
            event = threading.Event()
            if cancel:
                event.set()
            rows = iter([None]+[[1500,1500,1500,988,1000]]*4+[None])
            with self.assertRaises(ValueError):
                rb.exercise(lambda:sample(next(rows)), 3, "roll+", event)
            self.assertEqual(tx.call_args.args[1],rb.packet())

    @patch.object(rb, "run", return_value="centered")
    def test_route(self, run):
        import time
        msg = dict(vehicle_id="whoosh-01", action="roll+", observation_id="test", confirmed=True)
        bench.recent["test"] = time.monotonic()
        with self.assertRaises(ValueError):
            bench.radio(dict(msg,vehicle_id="so101-bench-01"))
        self.assertEqual(bench.radio(msg),"centered")
        with self.assertRaises(ValueError):
            bench.radio(msg)
        run.assert_called_once()
