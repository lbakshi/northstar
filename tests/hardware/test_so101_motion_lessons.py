"""Synthetic physical movement records never access a servo or a remote Git service."""

from copy import deepcopy
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from adapters.hardware import so101, so101_evidence, so101_training, so101_publish


class MotionLessonTests(TestCase):
    def setUp(self):
        self.arm = so101.reference()
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / "observations" / "session"
        self.folder.mkdir(parents=True)
        self.capture = dict(so101.identity(self.arm), captured_utc="2026-12-22T19:00:00+00:00",
                            motion_permitted=False, kind="physical-motion", simulation=False,
                            joint="gripper", action="step", outcome="complete", release="verified-off",
                            reason="settled", displacement_counts=18, peak_speed_raw=35,
                            issues=[], trace=[{"private": "/dev/cu.secret and token"}])

    def test_complete_description_uses_only_allowlisted_facts(self):
        result = so101_evidence.describe(self.capture, self.arm)
        self.assertEqual(result["outcome"], "complete")
        self.assertIn("+18 counts", result["evidence"])
        self.assertIn("35", result["evidence"])
        self.assertNotIn("/dev/", str(result))
        self.assertNotIn("token", str(result))

    def test_stop_and_failures_do_not_claim_completed_motion(self):
        for outcome, reason in (("stopped", "cancelled"), ("failed", "feedback")):
            capture = deepcopy(self.capture)
            capture.update(outcome=outcome, reason=reason, release="unconfirmed",
                           displacement_counts=None, peak_speed_raw=None,
                           issues=["/dev/cu.secret and token"], trace=[])
            result = so101_evidence.describe(capture, self.arm)
            self.assertEqual(result["outcome"], outcome)
            self.assertIn("not confirmed", result["evidence"])
            self.assertNotIn("/dev/", str(result))
            self.assertNotIn("completed", result["evidence"])

    def test_rejects_fake_or_incomplete_completion(self):
        mutations = (
            {"simulation": True}, {"motion_permitted": True}, {"joint": "elbow_flex"},
            {"release": "unconfirmed"}, {"reason": "feedback"}, {"issues": ["fault"]},
            {"displacement_counts": None}, {"peak_speed_raw": None}, {"trace": []},
            {"action": "stop-test"}, {"peak_speed_raw": -1}, {"displacement_counts": True},
            {"displacement_counts": 65535}, {"peak_speed_raw": 32768},
            {"reason": []},
        )
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                candidate = deepcopy(self.capture)
                candidate.update(mutation)
                with self.assertRaises(ValueError):
                    so101_evidence.describe(candidate, self.arm)

    def test_finish_records_paired_motion_lessons_and_never_publishes_private_trace(self):
        so101_training._save(self.folder / "capture.json", self.capture)
        pairs = []

        def local_publish(_root, entries):
            pairs.extend(entries)
            return {"commit": "local-test-only"}

        with patch.object(so101_publish, "git", return_value="a" * 40), patch.object(
                so101_publish, "publish", side_effect=local_publish):
            result = so101_training.finish(self.folder, self.arm)
        self.assertEqual(result["state"], "published")
        self.assertEqual(result["updates"], 1)
        self.assertTrue((self.folder / "training.json").exists())
        self.assertTrue((self.folder / "training.published").exists())
        self.assertEqual(len(pairs), 1)
        self.assertIn("Supervised movement", pairs[0][so101_publish.LEDGER])
        self.assertIn("Supervised movement", pairs[0][so101_publish.PLAYBOOK])
        self.assertNotIn("/dev/", str(pairs))
        self.assertNotIn("token", str(pairs))


if __name__ == "__main__":
    from unittest import main
    main()
