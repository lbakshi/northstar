"""Offline issue intake tests; no GitHub or hardware access."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from adapters.skydive.issues import GhIssueAPI

from adapters.skydive.issues import IssueQueue


def issue(number=1, *, author=42747310, title="Film the wrist", labels=None,
          state="open", updated="2026-12-25T00:00:00Z",
          created="2026-12-24T00:00:00Z", pr=False):
    row = {"id": number + 1000, "number": number, "user": {"id": author},
           "title": title, "labels": [{"name": name} for name in
                                     (["astra-task"] if labels is None else labels)],
           "state": state, "updated_at": updated, "created_at": created}
    if pr:
        row["pull_request"] = {"url": "example"}
    return row


class FakeAPI:
    def __init__(self, *rows):
        self.rows = {row["number"]: row for row in rows}
        self.fail = False
        self.closed = []
        self.fail_close = False

    def list(self):
        if self.fail:
            raise OSError("unavailable")
        return list(self.rows.values())

    def get(self, number):
        if self.fail:
            raise OSError("unavailable")
        return self.rows[number]

    def close(self, number):
        if self.fail_close:
            raise OSError("write failed")
        self.closed.append(number)
        self.rows[number] = dict(self.rows[number], state="closed")
        return self.rows[number]


class IssueQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "queue.json"

    def test_only_trusted_labelled_open_issues_and_never_prs(self):
        api = FakeAPI(issue(1), issue(2, author=999), issue(3, labels=[]),
                      issue(4, state="closed"), issue(5, pr=True),
                      issue(6, title="line\nbreak"))
        queue = IssueQueue(self.path, api=api)
        self.assertEqual([item["number"] for item in queue.pending()], [1])
        self.assertEqual(queue.pending()[0]["goal"], "Film the wrist")
        api.list = lambda: [issue(1), issue(1)]
        self.assertEqual(len(queue.pending()), 1)

    def test_pending_is_oldest_first_and_outage_is_visible(self):
        api = FakeAPI(issue(1, created="2026-12-25T00:00:00Z"),
                      issue(2, created="2026-12-24T00:00:00Z"))
        queue = IssueQueue(self.path, api=api)
        self.assertEqual([item["number"] for item in queue.pending()], [2, 1])
        api.fail = True
        with self.assertRaisesRegex(RuntimeError, "intake unavailable"):
            queue.pending()

    def test_claim_dedup_one_active_and_restart_latches(self):
        api = FakeAPI(issue(1), issue(2))
        queue = IssueQueue(self.path, api=api)
        first, second = queue.pending()
        queue.claim(first)
        with self.assertRaises(RuntimeError):
            queue.claim(second)
        self.assertEqual(queue.pending(), [])
        self.assertTrue(queue.current(first))
        restarted = IssueQueue(self.path, api=api)
        self.assertFalse(restarted.current(first))
        self.assertEqual([item["number"] for item in restarted.pending()], [2])
        with self.assertRaises(ValueError):
            restarted.claim(first)

    def test_edited_unlabelled_deleted_closed_and_api_failure_cancel(self):
        changes = (
            lambda api: api.rows.__setitem__(1, issue(1, title="Changed")),
            lambda api: api.rows.__setitem__(1, issue(1, labels=[])),
            lambda api: api.rows.pop(1),
            lambda api: api.rows.__setitem__(1, issue(1, state="closed")),
            lambda api: setattr(api, "fail", True),
        )
        for change in changes:
            with self.subTest(change=change), tempfile.TemporaryDirectory() as root:
                api = FakeAPI(issue(1))
                queue = IssueQueue(Path(root) / "queue.json", api=api)
                item = queue.pending()[0]
                queue.claim(item)
                change(api)
                self.assertFalse(queue.current(item))
                self.assertFalse(queue.current(item))
                queue.finish(item, "done", publish=True)
                self.assertEqual(api.closed, [])
                api.fail = False
                api.rows[1] = issue(1)
                self.assertEqual(queue.pending(), [])

    def test_claim_requires_same_fresh_version(self):
        api = FakeAPI(issue(1))
        queue = IssueQueue(self.path, api=api)
        item = queue.pending()[0]
        api.rows[1] = issue(1, updated="2026-12-25T00:00:01Z")
        with self.assertRaises(RuntimeError):
            queue.claim(item)
        self.assertFalse(self.path.exists())

    def test_done_closes_only_with_explicit_publish_and_fresh_confirmation(self):
        api = FakeAPI(issue(1), issue(2))
        queue = IssueQueue(self.path, api=api)
        first = queue.pending()[0]
        queue.claim(first)
        queue.finish(first, "done")
        self.assertEqual(api.closed, [])
        second = queue.pending()[0]
        queue.claim(second)
        queue.finish(second, "done", publish=True)
        self.assertEqual(api.closed, [2])
        self.assertEqual(queue.pending(), [])

    def test_gh_adapter_uses_bounded_argument_calls(self):
        class Result:
            stdout = '[[{"number": 1}], []]'
        with patch("adapters.skydive.issues.subprocess.run", return_value=Result()) as run:
            self.assertEqual(GhIssueAPI().list(), [{"number": 1}])
        args, kwargs = run.call_args
        self.assertEqual(args[0][:5], ["gh", "api", "--hostname", "github.com",
                                      "repos/lbakshi/northstar/issues?state=open&labels=astra-task&per_page=100"])
        self.assertIn("--paginate", args[0])
        self.assertIn("--slurp", args[0])
        self.assertEqual(kwargs["timeout"], 8)
        self.assertTrue(kwargs["check"])

    def test_failed_close_and_stop_never_retry(self):
        api = FakeAPI(issue(1), issue(2))
        queue = IssueQueue(self.path, api=api)
        first = queue.pending()[0]
        queue.claim(first)
        api.fail_close = True
        with self.assertRaisesRegex(RuntimeError, "close was not confirmed"):
            queue.finish(first, "done", publish=True)
        api.fail_close = False
        self.assertEqual([item["number"] for item in queue.pending()], [2])
        second = queue.pending()[0]
        queue.claim(second)
        queue.finish(second, "stopped")
        self.assertEqual(queue.pending(), [])
        self.assertEqual(api.closed, [])


if __name__ == "__main__":
    unittest.main()
