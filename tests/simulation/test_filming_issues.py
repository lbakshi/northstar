"""Offline GitHub label mirror checks; fake REST only."""

import unittest

from adapters.skydive.filming_issues import FilmingIssues
from adapters.skydive.astra_board import Board


def issue(number, *, running=False, author=42747310, updated="u1", created="c1",
          labels=None, title="Film wrist", pr=False):
    names = ["astra-task", "other"] if labels is None else labels
    if running:
        names.append("astra-running")
    row = {"number": number, "id": 1000 + number, "user": {"id": author},
           "title": title, "state": "open", "updated_at": updated,
           "created_at": created, "comments": 0, "labels": [{"name": name} for name in names]}
    if pr:
        row["pull_request"] = {}
    return row


class Fake(FilmingIssues):
    def __init__(self, *rows):
        self.rows = {row["number"]: row for row in rows}
        self.calls = []
        self.history = {}
        self.serial = 0
        self.fail = False

    def events(self, number):
        return self.history.get(number, [])

    def event(self, number, kind, label, actor=42747310):
        self.serial += 1
        self.history.setdefault(number, []).append(
            dict(id=self.serial, event=kind, label=dict(name=label), actor=dict(id=actor)))

    def relabel(self, number, actor=42747310):
        row = self.rows[number]
        if {"name": "astra-task"} not in row["labels"]:
            row["labels"].append({"name": "astra-task"})
            self.event(number, "labeled", "astra-task", actor)
            row["updated_at"] = f"relabel-{self.serial}"

    def list(self):
        if self.fail:
            raise OSError("offline")
        return list(self.rows.values())

    def get(self, number):
        if self.fail:
            raise OSError("offline")
        return self.rows[number]

    def _call(self, endpoint, *, method="GET", fields=()):
        self.calls.append((endpoint, method, tuple(fields)))
        number = int(endpoint.split("/")[1])
        row = self.rows[number]
        if method == "PATCH":
            row.update(field.split("=", 1) for field in fields)
            return row
        if method == "POST" and endpoint == f"issues/{number}/comments":
            self.rows[number] = dict(row, comments=row["comments"] + 1, updated_at="u3")
            return dict(id=2000 + number, body=fields[0].removeprefix("body="), created_at="u3",
                        issue_url=f"https://api.github.com/repos/lbakshi/northstar/issues/{number}")
        if method == "POST":
            names = [label["name"] for label in row["labels"]]
            names.extend(field.removeprefix("labels[]=") for field in fields)
            self.event(number, "labeled", names[-1])
        else:
            name = endpoint.rsplit("/", 1)[-1]
            self.event(number, "unlabeled", name)
            names = [label["name"] for label in row["labels"] if label["name"] != name]
        self.rows[number] = dict(row, labels=[{"name": name} for name in names],
                                 updated_at="u2")
        return self.rows[number]["labels"]


class FilmingIssuesTests(unittest.TestCase):
    def test_closed_active_and_waiting_issues_disappear_on_both_macs_without_label_writes(self):
        api = Fake(issue(1, running=True), issue(2), issue(3))
        boards = [Board(api), Board(api)]
        for board in boards:
            board.refresh()
            self.assertIsNotNone(board.snapshot()["active"])
            self.assertEqual(len(board.snapshot()["waiting"]), 2)
        api.rows[1].update(state="closed", state_reason="completed")
        api.rows[2].update(state="closed", state_reason="not_planned")
        for board in boards:
            board.refresh()
            view = board.snapshot()
            self.assertIsNone(view["active"])
            self.assertEqual(view["action"], "No claimed goal")
            self.assertEqual(len(view["waiting"]), 1)
            self.assertTrue(view["waiting"][0]["id"].startswith("issue-3-"))
        self.assertEqual(api.calls, [])

    def test_sorted_trusted_snapshots_and_one_active(self):
        api = Fake(issue(1, created="c2"), issue(2, created="c1", running=True),
                   issue(3, author=999), issue(4, labels=[]), issue(5, pr=True))
        active, waiting = api.snapshots()
        self.assertEqual(active["number"], 2)
        self.assertTrue(active["running"])
        self.assertEqual([row["number"] for row in waiting], [1])
        api.rows[1] = issue(1, running=True)
        with self.assertRaisesRegex(RuntimeError, "Multiple"):
            api.snapshots()

    def test_reserve_adds_only_running_label_and_confirms_changed_timestamp(self):
        api = Fake(issue(1))
        item = api.snapshots()[1][0]
        reserved = api.reserve({key: value for key, value in item.items()
                                if key != "running"})
        self.assertEqual(reserved["updated_at"], "u2")
        self.assertTrue(reserved["running"])
        self.assertEqual(api.calls, [("issues/1/labels", "POST", ("labels[]=astra-running",))])
        self.assertEqual([row["name"] for row in api.rows[1]["labels"]],
                         ["astra-task", "other", "astra-running"])
        with self.assertRaises(RuntimeError):
            api.reserve(item)
        self.assertEqual(len(api.calls), 1)

    def test_reserve_refuses_stale_or_existing_active(self):
        api = Fake(issue(1), issue(2, running=True))
        item = dict(api.snapshots()[1][0])
        with self.assertRaises(RuntimeError):
            api.reserve(item)
        self.assertEqual(api.calls, [])
        api.rows[2] = issue(2)
        api.rows[1] = issue(1, updated="u3")
        with self.assertRaises(RuntimeError):
            api.reserve(item)
        self.assertEqual(api.calls, [])
        with self.assertRaises(RuntimeError):
            api.reserve({key: value for key, value in item.items() if key != "running"})

    def test_fresh_claim_clears_prior_outcome_only_after_reserving(self):
        api = Fake(issue(1, labels=["astra-task", "other", "astra-failed", "astra-stopped"]))
        api.event(1, "labeled", "astra-stopped")
        api.event(1, "unlabeled", "astra-task")
        api.event(1, "labeled", "astra-task")
        claimed = api.reserve(api.snapshots()[1][0])
        self.assertEqual(api.calls, [
            ("issues/1/labels", "POST", ("labels[]=astra-running",)),
            ("issues/1/labels/astra-failed", "DELETE", ()),
            ("issues/1/labels/astra-stopped", "DELETE", ()),
        ])
        self.assertEqual(api.snapshots(), (claimed, []))
        self.assertEqual([label["name"] for label in api.rows[1]["labels"]],
                         ["astra-task", "other", "astra-running"])

    def test_retry_needs_actual_withdrawal_then_trusted_relabel_on_current_goal(self):
        api = Fake(issue(1, labels=["astra-task", "astra-failed"]))
        api.event(1, "labeled", "astra-task")
        api.event(1, "labeled", "astra-failed")
        api.rows[1].update(updated_at="changed", comments=2)
        self.assertEqual(api.snapshots(), (None, []))
        api.event(1, "unlabeled", "astra-task")
        api.event(1, "labeled", "astra-task", actor=999)
        self.assertEqual(api.snapshots(), (None, []))
        api.event(1, "unlabeled", "astra-task")
        api.event(1, "labeled", "astra-task", actor=38051882)
        waiting, = api.snapshots()[1]
        self.assertEqual(waiting["retry_event"], api.serial)
        api.event(1, "renamed", "")
        self.assertEqual(api.snapshots(), (None, []))
        with self.assertRaises(RuntimeError):
            api.reserve(waiting)
        self.assertEqual(api.calls, [])

    def test_relabel_changed_during_login_or_reopening_cannot_reuse_the_selection(self):
        api = Fake(issue(1, labels=["astra-stopped"]))
        api.event(1, "labeled", "astra-stopped")
        api.event(1, "unlabeled", "astra-task")
        api.relabel(1)
        original, = api.snapshots()[1]
        api.event(1, "unlabeled", "astra-task")
        api.event(1, "labeled", "astra-task")
        with self.assertRaisesRegex(RuntimeError, "Issue state changed"):
            api.reserve(original)
        api.event(1, "closed", "")
        api.event(1, "reopened", "")
        self.assertEqual(api.snapshots(), (None, []))
        self.assertEqual(api.calls, [])

    def test_task_first_stop_cleanup_still_needs_complete_trusted_history_and_new_label(self):
        for missing, actor, extra, expected in (
                (None, 38051882, None, True), ("start", 38051882, None, False),
                ("withdraw", 38051882, None, False), ("release", 38051882, None, False),
                (None, 999, None, False), (None, 42747310, None, False),
                (None, 38051882, "renamed", False)):
            with self.subTest(missing=missing, actor=actor, extra=extra):
                api = Fake(issue(1, labels=["astra-stopped"]))
                if missing != "start":
                    api.event(1, "labeled", "astra-running")
                api.event(1, "unlabeled", "astra-stopped")
                if missing != "withdraw":
                    api.event(1, "unlabeled", "astra-task", actor=38051882)
                api.event(1, "labeled", "astra-stopped", actor=actor)
                if extra:
                    api.event(1, extra, "")
                if missing != "release":
                    api.event(1, "unlabeled", "astra-running", actor=38051882)
                self.assertEqual(api.snapshots(), (None, []))
                api.relabel(1)
                waiting = api.snapshots()[1]
                self.assertEqual([row["retry_event"] for row in waiting],
                                 [api.serial] if expected else [])
                self.assertEqual(api.calls, [])

    def test_withdraw_and_release_remove_only_the_named_label(self):
        api = Fake(issue(1), issue(2, running=True))
        waiting = api.snapshots()[1][0]
        active = api.snapshots()[0]
        api.withdraw(waiting)
        api.release(active)
        self.assertEqual(api.calls, [("issues/1/labels/astra-task", "DELETE", ()),
                                     ("issues/2/labels/astra-running", "DELETE", ())])
        self.assertEqual([label["name"] for label in api.rows[1]["labels"]], ["other"])
        self.assertEqual([label["name"] for label in api.rows[2]["labels"]],
                         ["astra-task", "other"])
        with self.assertRaises(RuntimeError):
            api.release(active)
        self.assertEqual(len(api.calls), 2)

    def test_manual_close_during_withdrawal_prevents_another_label_write(self):
        api = Fake(issue(1, running=True))
        item = api.snapshots()[0]
        call = api._call

        def close_after_withdraw(*args, **kwargs):
            result = call(*args, **kwargs)
            api.rows[1]["state"] = "closed"
            return result

        api._call = close_after_withdraw
        api.withdraw(item)
        self.assertEqual(api.calls, [("issues/1/labels/astra-task", "DELETE", ())])
        self.assertEqual(api.snapshots(), (None, []))

    def test_write_failure_and_changed_issue_do_not_retry(self):
        api = Fake(issue(1))
        item = api.snapshots()[1][0]
        api.rows[1] = issue(1, title="Different")
        with self.assertRaises(RuntimeError):
            api.withdraw(item)
        self.assertEqual(api.calls, [])
        api.fail = True
        with self.assertRaises(OSError):
            api.reserve(item)
        self.assertEqual(api.calls, [])


if __name__ == "__main__":
    unittest.main()
