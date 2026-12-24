"""Synthetic Mac cold starts. Never enumerate devices, open a port or publish."""

from contextlib import nullcontext, redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from adapters.hardware import so101, so101_control as control, so101_motion as motion
from adapters.hardware import so101_training as training
from interfaces.commands.so101 import Request
from sim.so101.serial_bus import ColdGripperBus, _set_word, _word


STOP = Request("gripper", "stop-test", 1.5)
STEP = Request("gripper", "step", -1.5)
PORT = "/dev/cu.synthetic"


class MacStartupTests(TestCase):
    def setUp(self):
        self.arm = so101.reference()
        self.bus = ColdGripperBus(self.arm)
        _set_word(self.bus.images[6], 56, 1801)
        saved = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(so101, "OBSERVATIONS", saved))
        self.enterContext(patch.object(so101.so101_read, "usb_ports", side_effect=AssertionError))
        self.open = self.enterContext(patch.object(so101.so101_read, "open_port",
                                                  return_value=nullcontext(self.bus)))
        self.enterContext(patch.object(training.pub, "destination", return_value="offline"))
        self.enterContext(patch.object(training.pub, "git", return_value="a" * 40))
        self.enterContext(patch.object(training, "sync", return_value={"state": "pending"}))
        self.enterContext(patch.object(motion.sys, "stdin"))
        self.approve = self.enterContext(patch.object(motion, "_approve", return_value=True))
        self.enterContext(redirect_stderr(StringIO()))
        session = motion.MacGripper

        def synthetic(*args, **kwargs):
            return session(*args, now=self.bus.now, sleep=self.bus.sleep, **kwargs)

        self.enterContext(patch.object(motion, "MacGripper", side_effect=synthetic))

    def attempt(self, request=STOP, port=PORT):
        return motion._live(self.arm, request, port, measured=True)

    def writes(self):
        return [packet for packet in self.bus.packets if packet[4] == 3]

    def test_operator_option_is_not_an_astra_permission(self):
        with self.assertRaises(ValueError):
            Request.parse(dict(op="stop_test", joint="gripper", delta_deg=1, measured_start=True))
        with self.assertRaises(ValueError):
            self.attempt(Request("wrist_roll", "stop-test", 1))
        with self.assertRaises(ValueError):
            self.attempt(STEP)
        with redirect_stdout(StringIO()) as stdout:
            self.assertEqual(motion.main(["demo", "--measured-start"]), 0)
        report = json.loads(stdout.getvalue())
        self.assertTrue(report["simulation"])
        self.assertFalse(report["motion_permitted"])
        self.assertEqual(report["reason"], "stop-tested")
        self.open.assert_not_called()

    def test_cold_stop_then_one_fresh_step_and_private_evidence(self):
        def consent(record, stopped, token):
            self.assertFalse(stopped())
            self.assertEqual(record["startup"], "measured-gripper")
            self.assertEqual(record["start_counts"], _word(self.bus.images[6], 56))
            self.assertTrue(all(not image[40] for image in self.bus.images.values()))
            if token is None:
                self.assertEqual(len(self.bus.packets), 18)
                self.assertFalse(self.writes())
            return True
        self.approve.side_effect = consent
        result = self.attempt()
        self.assertEqual(result["reason"], "stop-tested", result["issues"])
        self.assertEqual(result["release"], "verified-off")
        self.assertTrue(all(p[4] == 2 for p in self.bus.packets[:36]))
        writes = self.writes()
        self.assertEqual([p[5] for p in writes[:4]], [48, 46, 41, 42])
        self.assertEqual(_word(writes[3], 6), 1801)
        self.assertEqual([p[6] for p in writes if p[5] == 40], [0])
        self.assertGreater(self.bus.now(), control.QUIET_S * 3)
        folder, = so101.OBSERVATIONS.glob("motion-*")
        record, stamp, summary = training._record(folder, self.arm)
        for text in training._entries(record, stamp, summary, self.arm).values():
            self.assertIn("Measured gripper startup", text)
            self.assertNotIn(PORT, text)
            self.assertNotIn("1801", text)
        with self.assertRaises(ValueError):
            motion._stop_evidence(self.arm, "gripper")
        with self.assertRaises(ValueError):
            self.attempt(STEP, "/dev/cu.other")
        self.assertEqual(self.open.call_count, 1)
        step = self.attempt(STEP)
        self.assertEqual(step["reason"], "settled", step["issues"])
        self.assertEqual(step["release"], "verified-off")
        self.assertLess(step["displacement_counts"], 0)
        self.assertEqual(self.approve.call_count, 2)
        self.assertEqual(self.approve.call_args.args[2], result["publication"]["session"])
        self.assertTrue(all(p[2] == 6 for p in self.writes()))
        with self.assertRaises(ValueError):
            self.attempt(STEP)
        self.assertEqual(self.open.call_count, 2)

    def test_stale_or_mixed_goals_and_bad_telemetry_stop_before_writes(self):
        for servo, address, value in ((1, 42, 2047), (6, 42, 1804), (2, 44, 1),
                                      (6, 62, 104), (5, 65, 1), (3, 40, 1)):
            with self.subTest(servo=servo, address=address):
                image = self.bus.images[servo]
                before = image[:]
                if address in (42, 44):
                    _set_word(image, address, value)
                else:
                    image[address] = value
                self.assertEqual(self.attempt()["outcome"], "failed")
                image[:] = before
        self.approve.assert_not_called()
        self.assertFalse(self.writes())

    def test_cancel_and_drift_during_approval_cannot_start_engagement(self):
        self.approve.return_value = False
        self.assertEqual(self.attempt()["reason"], "cancelled")
        for i in (2, 6):
            def change(*args):
                _set_word(self.bus.images[i], 56, _word(self.bus.images[i], 56) + 1)
                return True
            self.approve.side_effect = change
            self.assertEqual(self.attempt()["outcome"], "failed")
        self.assertFalse(self.writes())

    def test_stop_cannot_bridge_a_power_cycle(self):
        self.assertEqual(self.attempt()["reason"], "stop-tested")
        before = self.writes()
        _set_word(self.bus.images[6], 42, 0)
        failure = self.attempt(STEP)
        self.assertEqual(failure["reason"], "preflight")
        self.assertEqual(self.writes(), before)
        self.assertEqual(self.approve.call_count, 1)

    def test_changed_stop_capture_cannot_authorize_a_step(self):
        self.assertEqual(self.attempt()["reason"], "stop-tested")
        path, = so101.OBSERVATIONS.glob("motion-*/capture.json")
        capture = so101.load(path)
        capture["stop_excursion_counts"] += 1
        training._save(path, capture)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.attempt(STEP)
        self.assertEqual(self.open.call_count, 1)

    def test_ordinary_stop_cannot_authorize_measured_start(self):
        self.assertEqual(self.attempt()["reason"], "stop-tested")
        path, = so101.OBSERVATIONS.glob("motion-*/capture.json")
        capture = so101.load(path)
        del capture["startup"]
        training._save(path, capture)
        training.finish(path.parent, self.arm)
        with self.assertRaisesRegex(ValueError, "measured gripper stop"):
            self.attempt(STEP)
        self.assertEqual(self.open.call_count, 1)

    def test_silent_or_partial_bus_stops_at_first_missing_reply_without_writes(self):
        send = self.bus.write
        for missing in range(1, 7):
            for received in (0, 4):
                def truncate(packet):
                    size = send(packet)
                    if packet[2] == missing:
                        del self.bus._reply[received:]
                    return size

                with self.subTest(missing=missing, received=received):
                    self.bus.write = truncate
                    self.bus.packets.clear()
                    record = self.attempt()
                    self.assertEqual(record["reason"], "transport")
                    self.assertEqual(record["release"], "untouched")
                    self.assertEqual([p[2] for p in self.bus.packets], list(range(1, missing + 1)))
                    self.assertFalse(self.writes())
                    self.approve.assert_not_called()

    def test_no_torque_readback_never_falls_back_to_enable(self):
        self.bus.energizes = False
        result = self.attempt()
        self.assertEqual(result["outcome"], "failed")
        self.assertEqual([p[5] for p in self.writes()], [48, 46, 41, 42, 40])
        self.assertEqual(self.writes()[-1][6], 0)

    def test_lost_first_goal_ack_never_retries_position(self):
        send = self.bus.write

        def lost(packet):
            size = send(packet)
            if packet[4:6] == bytes((3, 42)):
                self.bus._reply.clear()
            return size

        self.bus.write = lost
        result = self.attempt()
        self.assertEqual(result["outcome"], "failed")
        self.assertEqual([p[5] for p in self.writes()], [48, 46, 41, 42, 40])
        self.assertEqual(result["release"], "verified-off")
        self.assertEqual(self.bus.images[6][40], 0)

    def test_changed_pose_invalidates_stop_and_failure_consumes_it(self):
        self.assertEqual(self.attempt()["reason"], "stop-tested")
        before = self.writes()
        _set_word(self.bus.images[3], 56, 2048)
        failed = self.attempt(STEP)
        self.assertEqual(failed["reason"], "preflight")
        self.assertEqual(self.writes(), before)
        _set_word(self.bus.images[3], 56, 2047)
        with self.assertRaises(ValueError):
            self.attempt(STEP)
        self.assertEqual(self.approve.call_count, 1)

    def test_stop_expires_even_during_second_consent(self):
        self.assertEqual(self.attempt()["reason"], "stop-tested")
        before = self.writes()
        now = datetime.now(timezone.utc)
        with patch.object(motion, "datetime") as clock:
            clock.now.side_effect = [now, now, now + timedelta(seconds=301)]
            failed = self.attempt(STEP)
        self.assertEqual(failed["reason"], "preflight")
        self.assertIn("expired", failed["issues"][0])
        self.assertEqual(self.writes(), before)
