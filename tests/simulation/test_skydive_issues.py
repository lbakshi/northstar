"""Offline issue intake tests; no GitHub or hardware access."""

import json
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

    def test_explicit_requeue_is_exact_one_use_and_keeps_claim_history(self):
        api = FakeAPI(issue(1))
        queue = IssueQueue(self.path, api=api)
        first = queue.pending()[0]
        queue.claim(first)
        queue.finish(first, "stopped")
        self.assertEqual(queue.pending(), [])
        waiting = dict(first, running=False)
        queue.allow_requeue(waiting)
        self.assertFalse(queue.seen(waiting))
        self.assertEqual(queue.pending(), [first])
        restarted = IssueQueue(self.path, api=api)
        self.assertFalse(restarted.seen(waiting))
        api.list = lambda: [api.rows[1], api.rows[1]]
        self.assertEqual(restarted.pending(), [first])
        with self.assertRaisesRegex(ValueError, "already claimed"):
            restarted.claim(first)
        api.rows[1] = issue(1, labels=["astra-task", "astra-running"],
                            updated="2026-12-25T00:00:01Z")
        reserved = dict(waiting, running=True,
                        updated_at="2026-12-25T00:00:01Z")
        restarted.claim(reserved, waiting=waiting)
        state = json.loads(self.path.read_text())
        self.assertEqual(state["seen"], [first["id"]])
        self.assertIsNone(state["requeue"])
        restarted.finish(reserved, "stopped")
        self.assertEqual(restarted.pending(), [])
        with self.assertRaisesRegex(ValueError, "already claimed"):
            restarted.claim(reserved, waiting=waiting)

    def test_requeue_rejects_changed_waiting_and_changed_reservation(self):
        api = FakeAPI(issue(1))
        queue = IssueQueue(self.path, api=api)
        first = queue.pending()[0]
        queue.claim(first)
        queue.finish(first, "stopped")
        waiting = dict(first, running=False)
        for changed in (issue(1, title="Changed"), issue(1, labels=[]),
                        issue(1, author=38051882), issue(1, state="closed"),
                        issue(1, labels=["astra-task", "astra-running"]),
                        issue(1, updated="2026-12-25T00:00:01Z")):
            with self.subTest(changed=changed):
                api.rows[1] = changed
                with self.assertRaises(RuntimeError):
                    queue.allow_requeue(waiting)
                self.assertTrue(queue.seen(waiting))
        api.rows[1] = issue(1)
        queue.allow_requeue(waiting)
        self.assertTrue(queue.seen(dict(waiting, updated_at="later")))
        # A reviewed edit can supersede an obsolete, unspent permission.
        edited_waiting = dict(waiting, updated_at="2026-12-25T00:00:02Z")
        api.rows[1] = issue(1, updated=edited_waiting["updated_at"])
        queue.allow_requeue(edited_waiting)
        self.assertTrue(queue.seen(waiting))
        self.assertFalse(queue.seen(edited_waiting))
        bad_waiting = dict(waiting, updated_at="later")
        api.rows[1] = issue(1, labels=["astra-task", "astra-running"],
                            updated="2026-12-25T00:00:01Z")
        reserved = dict(waiting, running=True,
                        updated_at="2026-12-25T00:00:01Z")
        with self.assertRaisesRegex(ValueError, "already claimed"):
            queue.claim(reserved, waiting=bad_waiting)
        self.assertEqual(queue._state["requeue"], edited_waiting)
        api.rows[1] = issue(1, labels=["astra-task", "astra-running"],
                            title="Changed", updated="2026-12-25T00:00:01Z")
        with self.assertRaisesRegex(RuntimeError, "changed before claim"):
            queue.claim(dict(reserved, updated_at="2026-12-25T00:00:02Z"),
                        waiting=edited_waiting)
        self.assertEqual(queue._state["requeue"], edited_waiting)

    def test_requeue_fails_closed_on_active_or_corrupt_saved_permission(self):
        api = FakeAPI(issue(1))
        queue = IssueQueue(self.path, api=api)
        first = queue.pending()[0]
        queue.claim(first)
        with self.assertRaises(RuntimeError):
            queue.allow_requeue(dict(first, running=False))
        queue.finish(first, "stopped")
        queue.allow_requeue(dict(first, running=False))
        queue.allow_requeue(dict(first, running=False))
        state = json.loads(self.path.read_text())
        self.assertEqual(state["version"], 1)
        for corrupt in (dict(first, running="false"),
                        dict(first, running=False, updated_at=42),
                        dict(first, running=False, id=9999)):
            with self.subTest(corrupt=corrupt):
                self.path.write_text(json.dumps(dict(state, requeue=corrupt)))
                with self.assertRaisesRegex(ValueError, "Invalid issue queue state"):
                    IssueQueue(self.path, api=api)
        self.path.write_text(json.dumps({"version": 1, "seen": [first["id"]],
                                         "active": None}))
        self.assertTrue(IssueQueue(self.path, api=api).seen(first))

    def test_requeue_claim_crash_consumes_permission(self):
        api = FakeAPI(issue(1))
        queue = IssueQueue(self.path, api=api)
        first = queue.pending()[0]
        waiting = dict(first, running=False)
        queue.claim(first)
        queue.finish(first, "stopped")
        queue.allow_requeue(waiting)
        api.rows[1] = issue(1, labels=["astra-task", "astra-running"],
                            updated="2026-12-25T00:00:01Z")
        reserved = dict(waiting, running=True,
                        updated_at="2026-12-25T00:00:01Z")
        queue.claim(reserved, waiting=waiting)
        after_crash = IssueQueue(self.path, api=api)
        self.assertFalse(after_crash.current(reserved))
        self.assertEqual(after_crash.pending(), [])
        self.assertEqual(json.loads(self.path.read_text())["seen"], [waiting["id"]])
        self.assertIsNone(json.loads(self.path.read_text())["requeue"])
        with self.assertRaisesRegex(ValueError, "already claimed"):
            after_crash.claim(reserved, waiting=waiting)


if __name__ == "__main__":
    unittest.main()
