"""Exercise the full training handoff with fake registers and a file-only origin."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from unittest.mock import patch

from adapters.hardware import so101, so101_training as training, so101_publish as pub
from test_so101 import registers
from test_so101_publish import LocalGit, pair


LIVE = ["--port", "/dev/cu.private", "--supported", "--approve-read"]
REVIEW = dict(setup="Unloaded on the same fixture.", finding="The lift gap persisted.",
              limitation="The samples cover one pose.", next_check="Compare the next supported read.")


class SessionTests(LocalGit):
    def setUp(self):
        super().setUp()
        self.saved = self.base / "Saved/observations"
        self.enterContext(patch.object(so101, "OBSERVATIONS", self.saved))
        self.enterContext(patch.object(training, "ROOT", self.first))
        self.arm = so101.reference()
        self.ports = self.enterContext(patch.object(so101.so101_read, "usb_ports", side_effect=AssertionError))
        self.open = self.enterContext(patch.object(so101.so101_read, "open_port"))
        self.read = self.enterContext(patch.object(so101.so101_read, "read_servo",
                                                  side_effect=lambda _, i: registers(self.arm, i)))

    def cli(self, *args, note=None, status=0):
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(StringIO()), patch("sys.stdin", StringIO(json.dumps(note))):
            self.assertEqual(so101.main(list(args)), status, output.getvalue()[-1200:])
        return json.loads(output.getvalue())

    def test_training_automatically_publishes_both_documents_after_close(self):
        original = pub.publish

        def after_close(*args):
            self.open.return_value.__exit__.assert_called_once()
            self.assertEqual(len(list(self.saved.glob("*/training.json"))), 1)
            return original(*args)

        with patch.object(pub, "publish", after_close):
            result = self.cli("train", *LIVE)
        update = result["publication"]
        self.assertEqual(update["state"], "published")
        self.assertEqual(update["commit"], pub.git(self.origin, "rev-parse", "HEAD"))
        self.assertEqual(self.read.call_count, 18)
        self.assertFalse(result["motion_permitted"])
        self.assertEqual(self.cli("sync-lessons")["updates"], 0)
        pub.git(self.second, "pull", "--ff-only")
        for filename in (pub.LEDGER, pub.PLAYBOOK):
            text = (self.second / filename).read_text()
            self.assertIn(f'id="so101-physical-{update["session"]}"', text)
            self.assertIn("18/18", text)
            self.assertIn("Next", text)
            self.assertNotRegex(text, r"\b2047\b")
            for private in ("dev/cu", "capture.json", "pose.json", "speed_setting_raw"):
                self.assertNotIn(private, text)
        self.assertIn("Motion remains paused", self.remote(pub.PLAYBOOK))
        self.assertEqual(pub.git(self.origin, "diff", "--name-only", "HEAD^", "HEAD").splitlines(),
                         [pub.PLAYBOOK, pub.LEDGER])

    def test_missing_approvals_and_diagnostics_never_publish(self):
        for args in (LIVE[:-1], LIVE[:2] + LIVE[-1:], LIVE[2:]):
            with self.assertRaises(SystemExit):
                self.cli("train", *args)
        self.open.assert_not_called()
        with patch.object(pub, "publish", side_effect=AssertionError):
            self.assertNotIn("publication", self.cli("observe", *LIVE))
            self.cli("reference")
            self.cli("summarize", str(next(self.saved.glob("*/capture.json"))))
            self.assertEqual(self.cli("sync-lessons")["state"], "up-to-date")
        self.assertFalse(list(self.saved.glob("*/training.json")))
        self.assertEqual(self.open.call_count, 1)

    def test_stopped_sessions_preserve_evidence_and_never_publish_raw_errors(self):
        for failure in (TimeoutError("secret /dev/cu.private"), KeyboardInterrupt()):
            self.read.side_effect = [registers(self.arm, 1), failure]
            result = self.cli("train", *LIVE, status=1)
            self.assertTrue(result["issues"])
            self.assertNotIn("summary", result)
            self.assertEqual(result["publication"]["state"], "published")
        for filename in (pub.LEDGER, pub.PLAYBOOK):
            text = self.remote(filename)
            self.assertEqual(text.count("1/18"), 2)
            self.assertEqual(text.count("· stopped"), 2)
            self.assertNotIn("secret", text)
            self.assertNotIn("/dev/", text)

    def test_review_is_bound_to_training_evidence_and_deduplicated(self):
        session = self.cli("train", *LIVE)["publication"]["session"]
        review = self.cli("record-lesson", session, note=REVIEW)
        self.assertEqual(review["state"], "published")
        self.assertEqual(self.cli("record-lesson", session, note=REVIEW)["updates"], 0)
        for name in (pub.LEDGER, pub.PLAYBOOK):
            self.assertEqual(self.remote(name).count(REVIEW["finding"]), 1)
            self.assertIn(REVIEW["next_check"], self.remote(name))
        self.assertIn(REVIEW["setup"], self.remote(pub.LEDGER))
        self.assertIn(REVIEW["limitation"], self.remote(pub.PLAYBOOK))
        for bad in (dict(REVIEW, notes="extra"), dict(REVIEW, setup="/Users/private"),
                    dict(REVIEW, finding="a\n## forged heading"), dict(REVIEW, setup="secret token"),
                    dict(REVIEW, finding=""), dict(REVIEW, finding="https://example.com")):
            with self.assertRaises(ValueError):
                self.cli("record-lesson", session, note=bad)
        with self.assertRaises(ValueError):
            self.cli("record-lesson", "0" * 20, note=REVIEW)
        self.assertEqual(self.open.call_count, 1)

    def test_offline_read_then_retry_without_any_hardware(self):
        with patch.object(pub, "fetch_head", side_effect=pub.Pending("Offline")):
            result = self.cli("train", *LIVE, status=3)
        self.assertEqual(result["publication"]["state"], "pending")
        self.assertFalse(list(self.saved.glob("*/*.published")))
        self.assertIn("18/18", next(self.saved.glob("*/training.json")).read_text())
        self.assertNotIn("18/18", self.remote(pub.LEDGER))
        self.open.side_effect = AssertionError
        ready = self.cli("sync-lessons")
        self.assertEqual(ready["updates"], 1)
        self.assertEqual(ready["state"], "published")
        self.assertEqual(self.cli("sync-lessons")["updates"], 0)
        self.assertEqual(self.remote(pub.PLAYBOOK).count("18/18"), 1)
        self.assertEqual(self.open.call_count, 1)

    def test_pending_lesson_follows_checkout_to_main_without_repeating_read(self):
        pub.git(self.first, "switch", "-c", "codex/so101-training", "--track", "origin/main")
        update = self.cli("train", *LIVE, status=3)["publication"]
        self.assertEqual(update["state"], "pending")
        self.assertIn("origin/main", update["reason"])
        self.open.side_effect = AssertionError
        pub.git(self.first, "switch", "--detach", "origin/main")
        self.assertEqual(self.cli("sync-lessons", status=3)["state"], "pending")
        self.assertEqual(pub.git(self.origin, "rev-list", "--count", "main"), "1")
        pub.git(self.first, "switch", "main")
        ready = self.cli("sync-lessons")
        self.assertEqual(ready["state"], "published")
        self.assertEqual(self.cli("sync-lessons")["updates"], 0)
        pub.git(self.second, "pull", "--ff-only")
        self.assertEqual(pub.git(self.second, "rev-parse", "main"), ready["commit"])
        anchor = f'id="so101-physical-{update["session"]}"'
        for name in (pub.LEDGER, pub.PLAYBOOK):
            self.assertEqual((self.second / name).read_text().count(anchor), 1)
        self.assertEqual(self.open.call_count, 1)

    def test_lost_confirmation_then_new_session_preserves_both_exactly_once(self):
        original = pub.fetch_head
        with patch.object(pub, "fetch_head", side_effect=[original(self.first), pub.Pending("Interrupted")]):
            first = self.cli("train", *LIVE, status=3)
        self.assertEqual(first["publication"]["state"], "pending")
        self.assertEqual(self.remote(pub.LEDGER).count("18/18"), 1)
        self.assertEqual(self.cli("train", *LIVE)["publication"]["updates"], 2)
        for name in (pub.LEDGER, pub.PLAYBOOK):
            self.assertEqual(self.remote(name).count("18/18"), 2)
        self.assertEqual(pub.git(self.origin, "rev-list", "--count", "HEAD"), "3")

    def test_training_rebuilds_once_if_another_mac_publishes_first(self):
        original = pub.git
        raced = False

        def race(root, *args):
            nonlocal raced
            if args[0] == "push" and not raced:
                raced = True
                pub.publish(self.second, [pair("other-mac")])
            return original(root, *args)

        with patch.object(pub, "git", race):
            update = self.cli("train", *LIVE)["publication"]
        self.assertEqual(update["state"], "published")
        self.assertEqual(self.open.call_count, 1)
        for name in (pub.PLAYBOOK, pub.LEDGER):
            self.assertIn(pair("other-mac")[name], self.remote(name))
            self.assertEqual(self.remote(name).count("18/18"), 1)

    def test_edited_capture_stays_local_and_does_not_block_a_later_read(self):
        with patch.object(pub, "publish", side_effect=pub.Pending("Offline")):
            self.cli("train", *LIVE, status=3)
        path = next(self.saved.glob("*/capture.json"))
        capture = so101.load(path)
        capture["simulation"] = True
        path.write_text(json.dumps(capture))
        update = self.cli("train", *LIVE, status=3)["publication"]
        self.assertEqual(update["blocked"], 1)
        self.assertEqual(update["updates"], 1)
        self.assertEqual(self.remote(pub.LEDGER).count("18/18"), 1)
        self.assertFalse((path.parent / "training.published").exists())
