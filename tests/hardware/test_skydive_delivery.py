import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from adapters.skydive.delivery import release as r
from adapters.skydive.delivery.serve import website


class TestRelease(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.old = "a" * 40
        self.new = "b" * 40
        self.files = {"index.html": b'<script src="app.js"></script>', "app.js": b"old"}
        r.activate(self.home, self.old, 1, self.files)
        (self.home / "trusted.yml").write_bytes(b"trusted")
        repo = dict(id=r.REPO_ID)
        self.run_info = dict(
            id=32,
            workflow_id=r.WORKFLOW,
            path=r.PATH,
            repository=repo,
            head_repository=repo,
            head_branch="main",
            event="push",
            status="completed",
            conclusion="success",
            run_number=2,
            run_attempt=1,
            head_sha=self.new,
        )
        self.approval = dict(
            state="approved",
            user=dict(id=r.REVIEWER),
            environments=[dict(id=r.ENVIRONMENT, name="skydive-production")],
        )

    def poll(self, workflow=b"trusted", js=b"new"):
        with (
            patch.object(
                r,
                "api",
                side_effect=[dict(workflow_runs=[self.run_info]), [self.approval]],
            ),
            patch.object(
                r, "raw", side_effect=[workflow, self.files["index.html"], js]
            ),
        ):
            r.poll(self.home)

    def test_atomic(self):
        old_url = "/app.js?revision=" + self.old
        self.assertIn(old_url[1:].encode(), website(self.home, "/")[2])
        self.poll()
        self.assertEqual(website(self.home, old_url)[2], b"old")
        self.assertEqual(website(self.home, "/app.js")[2], b"new")
        self.assertEqual(json.loads((self.home / "current").read_text())["number"], 2)
        self.assertIsNone(website(self.home, "/app.js?revision=../runtime"))

    def test_reject(self):
        for key, bad in dict(
            event="pull_request",
            head_branch="dev",
            head_repository=dict(id=5),
            run_number=1,
            run_attempt=2,
            conclusion="failure",
            status="waiting",
            path="other",
            workflow_id=1,
            head_sha="../",
        ).items():
            self.assertFalse(r.eligible(dict(self.run_info, **{key: bad}), 1), key)
        for key, bad in dict(
            user=dict(id=2), state="rejected", environments=[]
        ).items():
            self.assertFalse(r.reviewed([dict(self.approval, **{key: bad})]))

    def test_rollback(self):
        self.poll()
        with self.assertRaises(ValueError):
            r.rollback(self.home)
        (self.home / "PAUSE").touch()
        r.rollback(self.home)
        (self.home / "PAUSE").unlink()
        self.poll()
        self.assertEqual(website(self.home, "/app.js")[2], b"old")

    def test_unfinished_or_unsuccessful_checks_never_fetch_site(self):
        for status, result in (
            ("waiting", None), ("completed", "failure"),
            ("completed", "cancelled"), ("completed", "skipped"),
        ):
            run = dict(self.run_info, status=status, conclusion=result)
            with (
                self.subTest(status=status, result=result),
                patch.object(r, "api", return_value={"workflow_runs": [run]}) as api,
                patch.object(r, "raw") as raw,
            ):
                r.poll(self.home)
                api.assert_called_once()
                raw.assert_not_called()
                self.assertEqual(website(self.home, "/")[0], self.old)

    def test_workflow_rotation_requires_exact_local_review(self):
        workflow = (Path(__file__).resolve().parents[2] / r.PATH).read_bytes()
        with self.assertRaisesRegex(ValueError, "Workflow changed"):
            self.poll(workflow=workflow)
        self.assertEqual(website(self.home, "/")[0], self.old)

        # Rotate the fixture pin. An approved run under the old policy is now stale.
        (self.home / "trusted.yml").write_bytes(workflow)
        with self.assertRaisesRegex(ValueError, "Workflow changed"):
            self.poll(workflow=b"trusted")
        self.assertEqual(website(self.home, "/")[0], self.old)
        self.poll(workflow=workflow)
        self.assertEqual(website(self.home, "/")[0], self.new)

    def test_freeze(self):
        for args in [dict(workflow=b"edited"), dict(js=b"")]:
            with self.assertRaises(ValueError):
                self.poll(**args)
        (self.home / "PAUSE").touch()
        self.poll()
        self.assertEqual(website(self.home, "/")[0], self.old)
