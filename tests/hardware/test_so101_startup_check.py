"""Offline checks for the saved Mac startup report; no ports or hardware."""

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import os
import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from adapters.hardware import so101, so101_control, so101_startup_check as check
from interfaces.commands.so101 import Request
from test_so101 import registers


class StartupCheckTests(TestCase):
    def setUp(self):
        self.arm = so101.reference()
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(so101.so101_read, "open_port",
                                       side_effect=AssertionError("port opened")))
        self.enterContext(patch.object(so101.so101_read, "usb_ports",
                                       side_effect=AssertionError("port listed")))

    def motion(self):
        capture = so101_control.capture(self.arm, Request("gripper", "step", 1), simulation=False)
        row = so101.decode(registers(self.arm, 1))
        row["goal_counts"] = 0
        capture.update(reason="preflight", first_failure="preflight",
                       issues=["shoulder_pan goal unset. Ordinary torque enable blocked"],
                       trace=[dict(phase="preflight", joint="shoulder_pan", reading=row)])
        return capture

    def observation(self):
        with patch.object(so101.so101_read, "read_servo",
                          side_effect=lambda _, index: registers(self.arm, index)):
            capture = so101.capture(object(), self.arm)
        for sweep in capture["samples"]:
            sweep["shoulder_pan"]["goal_counts"] = 0
        return capture

    def test_exact_unset_motion_requires_matching_event_and_no_write(self):
        good = self.motion()
        report = check.diagnose(good, self.arm)
        self.assertEqual(report["status"], "confirmed_unset_rejection")
        self.assertEqual(report["blocking_joint"], "shoulder_pan")
        self.assertFalse(report["motion_permitted"])
        self.assertTrue(report["historical_only"])
        self.assertEqual(report["captured_utc"], good["captured_utc"])
        for mutation in (
            lambda c: c["trace"].clear(),
            lambda c: c["trace"][0].update(joint="gripper"),
            lambda c: c["trace"][0]["reading"].update(goal_counts=2047),
            lambda c: c["trace"].append(dict(phase="configure", address=40, value=1)),
            lambda c: c.update(release="unconfirmed"),
            lambda c: c.update(reason="feedback"),
            lambda c: c["issues"].append("other failure"),
            lambda c: c.update(startup="measured-gripper"),
        ):
            altered = deepcopy(good)
            mutation(altered)
            with self.subTest(mutation=mutation):
                self.assertNotEqual(check.diagnose(altered, self.arm)["status"],
                                    "confirmed_unset_rejection")

    def test_complete_motion_and_clean_stationary_are_not_failures(self):
        motion = self.motion()
        motion.update(outcome="complete", reason="settled", release="verified-off",
                      issues=[], displacement_counts=0, peak_speed_raw=0)
        self.assertEqual(check.diagnose(motion, self.arm)["status"], "no_unset_evidence")
        stationary = self.observation()
        for sweep in stationary["samples"]:
            sweep["shoulder_pan"]["goal_counts"] = 2047
        self.assertEqual(check.diagnose(stationary, self.arm)["status"], "no_unset_evidence")

    def test_stationary_unset_is_only_stationary_evidence(self):
        report = check.diagnose(self.observation(), self.arm)
        self.assertEqual(report["status"], "stationary_unset_only")
        self.assertIn("stationary", report["explanation"].lower())

    def test_transport_and_invalid_records_do_not_expose_private_fields(self):
        motion = self.motion()
        motion.update(reason="transport", issues=["/dev/cu.private secret 1378"], trace=[])
        report = check.diagnose(motion, self.arm)
        self.assertEqual(report["status"], "other_failure")
        self.assertIn("communication", report["explanation"])
        for private in ("/dev/", "secret", "1378", "trace", "issues"):
            self.assertNotIn(private, str(report))
        for mutation in (
            lambda c: c.update(simulation=True),
            lambda c: c.update(arm_id="wrong"),
            lambda c: c.pop("captured_utc"),
            lambda c: c.update(motion_permitted=True),
        ):
            altered = deepcopy(motion)
            mutation(altered)
            with self.subTest(mutation=mutation):
                self.assertEqual(check.diagnose(altered, self.arm)["status"],
                                 "incomplete_capture")

    def test_cli_rejects_link_and_nonregular_before_read(self):
        good = self.folder / "capture.json"
        good.write_text(json.dumps(self.motion()))
        fifo = self.folder / "pipe"
        os.mkfifo(fifo)
        for source in (good, self.folder / "link.json", self.folder, fifo):
            if source.name == "link.json":
                source.symlink_to(good)
            output = StringIO()
            with self.subTest(source=source), redirect_stdout(output):
                code = check.main([str(source)])
            report = json.loads(output.getvalue())
            self.assertEqual(report["status"],
                             "confirmed_unset_rejection" if source == good else "incomplete_capture")
            self.assertEqual(code, 0 if source == good else 2)
            self.assertNotIn(str(source), output.getvalue())

    def test_incomplete_stationary_read_is_not_unset_evidence(self):
        capture = self.observation()
        capture["samples"].pop()
        self.assertEqual(check.diagnose(capture, self.arm)["status"], "incomplete_capture")

    def test_cli_malformed_json_has_no_private_content(self):
        path = self.folder / "capture.json"
        path.write_text('{"private":"/dev/cu.secret"')
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(check.main([str(path)]), 2)
        self.assertEqual(json.loads(output.getvalue())["status"], "incomplete_capture")
        self.assertNotIn("/dev/", output.getvalue())


if __name__ == "__main__":
    from unittest import main
    main()
