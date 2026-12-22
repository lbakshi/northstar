"""Exercise motion through stop evidence and recovery using a file-only remote."""

from contextlib import nullcontext, redirect_stderr
from io import StringIO
from unittest.mock import patch

from adapters.hardware import so101, so101_control, so101_motion, so101_publish as pub
from adapters.hardware import so101_training as training
from interfaces.commands.so101 import Request
from sim.so101.serial_bus import Bus
from test_so101_publish import LocalGit


class MotionPublicationTests(LocalGit):
    def test_stopped_failed_and_completed_attempts_share_only_paired_lessons(self):
        arm = so101.reference()
        saved = self.base / "Saved/observations"
        self.enterContext(patch.object(so101, "OBSERVATIONS", saved))
        self.enterContext(patch.object(training, "ROOT", self.first))
        self.enterContext(patch.object(so101_motion.sys, "stdin"))
        self.enterContext(patch.object(so101.so101_read, "usb_ports", side_effect=AssertionError))
        port = self.enterContext(patch.object(so101.so101_read, "open_port"))
        approve = self.enterContext(patch.object(so101_motion, "_approve"))
        session = so101_control.Session
        bus = Bus(arm)

        def synthetic(*args, **kwargs):
            return session(*args, now=bus.now, sleep=bus.sleep, **kwargs)

        self.enterContext(patch.object(so101_control, "Session", side_effect=synthetic))
        self.enterContext(redirect_stderr(StringIO()))

        def attempt(action):
            return so101_motion._live(arm, Request("gripper", action, 1.5), "/dev/cu.private")

        with self.assertRaises(ValueError):
            attempt("return")
        port.assert_not_called()

        port.return_value = nullcontext(bus)
        approve.return_value = True
        trial = attempt("stop-test")
        self.assertEqual(trial["reason"], "stop-tested")
        self.assertEqual(trial["publication"]["state"], "published")
        self.assertEqual(so101_motion._stop_evidence(arm, "gripper"), trial["publication"]["session"])
        result = attempt("return")
        self.assertEqual(result["outcome"], "complete")
        self.assertEqual(result["start_counts"], trial["endpoints"][0]["measured_counts"])
        self.assertLessEqual(abs(result["displacement_counts"]), 2)
        approve.return_value = False
        stop = attempt("step")
        self.assertEqual(stop["outcome"], "stopped")
        self.assertEqual(stop["release"], "untouched")
        with self.assertRaises(ValueError):
            attempt("return")
        port.side_effect = OSError("private failure detail")
        with patch.object(pub, "publish", side_effect=pub.Pending("offline")):
            failure = attempt("stop-test")
        self.assertEqual(failure["publication"]["state"], "pending")
        self.assertEqual(failure["outcome"], "failed")
        self.assertEqual(training.sync(saved, arm)["updates"], 1)
        self.assertEqual(training.sync(saved, arm)["updates"], 0)
        self.assertEqual(port.call_count, 4)
        self.assertEqual(len(list(saved.glob("motion-*/training.published"))), 4)
        for filename in (pub.LEDGER, pub.PLAYBOOK):
            text = self.remote(filename)
            self.assertEqual(text.count("Supervised movement"), 4)
            for capture in (trial, result, stop, failure):
                self.assertIn(capture["publication"]["session"], text)
            for private in ("cu.private", "private failure", "position_counts", "elapsed_s", "2047"):
                self.assertNotIn(private, text)
