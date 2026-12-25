"""Local, single-worker intake of explicitly labelled Northstar issues.

Issue titles are untrusted goal data. This module never interprets them as instructions.
The caller must independently supervise any action proposed from a goal.
"""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading


REPOSITORY = "lbakshi/northstar"
LABEL = "astra-task"
RUNNING = "astra-running"
OUTCOME_LABELS = {"failed": "astra-failed", "stopped": "astra-stopped"}
TRUSTED_AUTHORS = {42747310, 38051882}


class GhIssueAPI:
    """Small GitHub REST adapter, replaceable by a fake in tests."""

    def _call(self, endpoint, *, method="GET", fields=()):
        command = ["gh", "api", "--hostname", "github.com",
                   f"repos/{REPOSITORY}/{endpoint}", "--method", method]
        for field in fields:
            command.extend(("-f", field))
        if endpoint.startswith("issues?"):
            command.extend(("--paginate", "--slurp"))
        result = subprocess.run(command, capture_output=True, text=True, timeout=8, check=True)
        return json.loads(result.stdout)

    def list(self):
        pages = self._call("issues?state=open&labels=astra-task&per_page=100")
        if not isinstance(pages, list) or any(not isinstance(page, list) for page in pages):
            raise ValueError("Invalid issue list")
        return [issue for page in pages for issue in page]

    def get(self, number):
        return self._call(f"issues/{number}")

    def comment(self, number, body):
        receipt = self._call(f"issues/{number}/comments", method="POST", fields=(f"body={body}",))
        if (not isinstance(receipt, dict) or type(receipt.get("id")) is not int or receipt["id"] < 1
                or receipt.get("issue_url") != f"https://api.github.com/repos/{REPOSITORY}/issues/{number}"
                or receipt.get("body") != body
                or not isinstance(receipt.get("created_at"), str) or not receipt["created_at"]):
            raise ValueError("Unexpected issue comment receipt")
        return receipt["created_at"]

    def close(self, number):
        return self._call(f"issues/{number}", method="PATCH",
                          fields=("state=closed", "state_reason=completed"))

    def _change_outcome_label(self, issue, label, *, add):
        """Change one flag without replacing anyone else's labels. Recheck before proceeding."""
        item = _identity(issue)
        if not item or not item.get("running") or label not in OUTCOME_LABELS.values():
            raise RuntimeError("Cannot confirm the running issue")
        expected = {entry["name"] for entry in issue["labels"]}
        endpoint = f"issues/{item['number']}/labels"
        if add:
            expected.add(label)
            self._call(endpoint, method="POST", fields=(f"labels[]={label}",))
        else:
            expected.remove(label)
            self._call(f"{endpoint}/{label}", method="DELETE")
        after = self.get(item["number"])
        if (_identity(after) != dict(item, updated_at=after["updated_at"])
                or {entry["name"] for entry in after["labels"]} != expected
                or after.get("body") != issue.get("body")
                or after.get("comments") != issue.get("comments")):
            raise RuntimeError("Issue changed during status update")
        return after

    def _remove_queue_labels(self, fresh):
        number = fresh["number"]
        self._call(f"issues/{number}/labels/{LABEL}", method="DELETE")
        if fresh["running"]:
            # Withdrawal itself cancels the run. Never remove the running
            # marker from a closed or freshly requeued issue.
            after = self.get(number)
            names = {label["name"] for label in after["labels"]}
            if (after["id"] == fresh["id"] and after.get("state") == "open"
                    and RUNNING in names and LABEL not in names):
                self._call(f"issues/{number}/labels/{RUNNING}", method="DELETE")

    def flag_and_withdraw(self, issue, outcome):
        after = self._change_outcome_label(issue, OUTCOME_LABELS[outcome], add=True)
        self._remove_queue_labels(_identity(after))


def _identity(issue):
    """Return a stable snapshot only for an eligible issue."""
    if not isinstance(issue, dict) or "pull_request" in issue:
        return None
    author = issue.get("user")
    labels = issue.get("labels")
    number, issue_id = issue.get("number"), issue.get("id")
    title, updated = issue.get("title"), issue.get("updated_at")
    if (not isinstance(author, dict) or issue.get("state") != "open"
            or not isinstance(labels, list)
            or not any(isinstance(label, dict) and label.get("name") == LABEL
                       for label in labels)):
        return None
    item = {"number": number, "id": issue_id, "author_id": author.get("id"),
            "goal": title, "updated_at": updated}
    if any(isinstance(label, dict) and label.get("name") == RUNNING for label in labels):
        item["running"] = True
    return item if _valid_snapshot(item, running=None) else None


_SNAPSHOT_KEYS = {"number", "id", "author_id", "goal", "updated_at"}


def _valid_snapshot(item, *, running):
    """Validate local snapshots before trusting or persisting retry state."""
    if not isinstance(item, dict) or set(item) not in (
            _SNAPSHOT_KEYS, _SNAPSHOT_KEYS | {"running"}):
        return False
    active = item.get("running", False)
    if type(active) is not bool or (running is not None and active is not running):
        return False
    goal = item.get("goal")
    return (type(item.get("number")) is int and item["number"] > 0
            and type(item.get("id")) is int and item["id"] > 0
            and type(item.get("author_id")) is int
            and item["author_id"] in TRUSTED_AUTHORS
            and isinstance(goal, str) and bool(goal.strip()) and len(goal) <= 160
            and not any(ord(char) < 32 or ord(char) == 127 for char in goal)
            and isinstance(item.get("updated_at"), str)
            and bool(item["updated_at"]))


class IssueQueue:
    """One active claim, durable history, and one explicit retry permission."""

    def __init__(self, path: Path, api=None):
        self.path = Path(path)
        self.api = api if api is not None else GhIssueAPI()
        self._lock = threading.RLock()
        if self.path.exists():
            if self.path.is_symlink():
                raise ValueError("Issue queue path must not be a symlink")
            self._state = json.loads(self.path.read_text())
            if (not isinstance(self._state, dict)
                    or type(self._state.get("version")) is not int
                    or self._state["version"] != 1
                    or not isinstance(self._state.get("seen"), list)
                    or any(type(value) is not int or value < 1
                           for value in self._state["seen"])
                    or len(set(self._state["seen"])) != len(self._state["seen"])
                    or (self._state.get("active") is not None
                        and (not _valid_snapshot(self._state["active"], running=None)
                             or self._state["active"].get("id") not in self._state["seen"]))):
                raise ValueError("Invalid issue queue state")
            allowed = self._state.get("requeue")
            if (set(self._state) not in ({"version", "seen", "active"},
                                         {"version", "seen", "active", "requeue"})
                    or (allowed is not None and (
                        not _valid_snapshot(allowed, running=False)
                        or allowed["id"] not in self._state["seen"]
                        or (self._state["active"] or {}).get("id") == allowed["id"]))):
                raise ValueError("Invalid issue queue state")
            self._state.setdefault("requeue", None)
        else:
            self._state = {"version": 1, "seen": [], "active": None,
                           "requeue": None}
        # An interrupted process must never resume a previous claim.
        if self._state["active"] is not None:
            self._state["active"] = None
            self._save()

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(self._state, sort_keys=True, separators=(",", ":")).encode()
        descriptor, name = tempfile.mkstemp(prefix=".issue-queue-", dir=self.path.parent)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.path)
            directory = os.open(self.path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            Path(name).unlink(missing_ok=True)

    def _latch(self):
        self._state["active"] = None
        self._save()

    def pending(self) -> list[dict]:
        with self._lock:
            try:
                issues = self.api.list()
                if not isinstance(issues, list):
                    raise ValueError("Invalid issue list")
                if self._state["active"] is not None:
                    self._check(self._state["active"], raise_api=True)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                if self._state["active"] is not None:
                    self._latch()
                raise RuntimeError("Issue intake unavailable") from error
            if self._state["active"] is not None:
                return []
            seen = set(self._state["seen"])
            listed = set()
            pending = []
            for issue in issues:
                item = _identity(issue)
                if (item is not None and not item.get("running")
                        and item["id"] not in listed
                        and (item["id"] not in seen or self._permitted(item))):
                    created = issue.get("created_at")
                    if not isinstance(created, str) or not created:
                        raise RuntimeError("Issue intake unavailable: missing creation time")
                    pending.append((created, item["number"], item))
                    listed.add(item["id"])
            return [item for _, _, item in sorted(pending)]

    def seen(self, item):
        with self._lock:
            if not _valid_snapshot(item, running=False):
                raise ValueError("Invalid issue snapshot")
            return item["id"] in self._state["seen"] and not self._permitted(item)

    def _permitted(self, item):
        allowed = self._state["requeue"]
        return allowed is not None and self._same_snapshot(item, allowed)

    def allow_requeue(self, item: dict) -> None:
        """Save one already claimed, freshly confirmed waiting issue for retry."""
        with self._lock:
            if self._state["active"] is not None:
                raise RuntimeError("An issue is already active")
            if (not _valid_snapshot(item, running=False)
                    or item["id"] not in self._state["seen"]):
                raise ValueError("Issue is not an eligible previous claim")
            try:
                fresh = _identity(self.api.get(item["number"]))
            except (OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError) as error:
                raise RuntimeError("Cannot confirm waiting issue") from error
            if fresh is None or fresh.get("running") or not self._same_snapshot(fresh, item):
                raise RuntimeError("Issue changed before requeue")
            self._state["requeue"] = dict(item)
            self._save()

    @staticmethod
    def _same_snapshot(left, right):
        return dict(left, running=left.get("running", False)) == dict(
            right, running=right.get("running", False))

    def claim(self, item: dict, *, waiting=None) -> None:
        with self._lock:
            if self._state["active"] is not None:
                raise RuntimeError("An issue is already active")
            if not _valid_snapshot(item, running=True if waiting is not None else None):
                raise ValueError("Invalid issue snapshot")
            retry = item["id"] in self._state["seen"]
            if waiting is not None and (
                    not _valid_snapshot(waiting, running=False)
                    or any(item[key] != waiting[key]
                           for key in ("id", "number", "author_id", "goal"))):
                raise ValueError("Invalid waiting issue snapshot")
            if retry and (not _valid_snapshot(waiting, running=False)
                          or not self._permitted(waiting)):
                raise ValueError("Issue was already claimed")
            try:
                fresh = _identity(self.api.get(item["number"]))
            except (OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError) as error:
                raise RuntimeError("Cannot confirm issue") from error
            if fresh != item:
                raise RuntimeError("Issue changed before claim")
            if not retry:
                self._state["seen"].append(item["id"])
            else:
                self._state["requeue"] = None
            self._state["active"] = dict(item)
            self._save()

    def _check(self, item, *, raise_api=False):
        """Return the current GitHub issue only while it matches the original claim."""
        if self._state["active"] != item:
            return None
        try:
            issue = self.api.get(item["number"])
            fresh = _identity(issue)
        except (OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError) as error:
            self._latch()
            if raise_api:
                raise RuntimeError("Issue intake unavailable") from error
            return None
        if fresh != item:
            self._latch()
            return None
        return issue

    def current(self, item: dict) -> bool:
        """Fresh confirmation for an independent monitor; never writes to GitHub."""
        with self._lock:
            return self._check(item) is not None

    def _publish(self, item, before, summary, outcome):
        number = item["number"]
        comments = before.get("comments")
        if type(comments) is not int or comments < 0:
            raise RuntimeError("Cannot confirm issue comment count")
        try:
            if not isinstance(summary, str) or not summary.strip():
                raise ValueError("Missing issue summary")
            posted_at = self.api.comment(number, summary)
        except (OSError, ValueError, subprocess.SubprocessError):
            raise RuntimeError("Issue comment was not confirmed. Check GitHub before continuing.") from None

        try:
            # Our comment can change updated_at. Accept only that change and one
            # new comment, with the same open issue, author, task and labels.
            after = self.api.get(number)
            fresh = _identity(after)
            if (fresh not in (item, dict(item, updated_at=posted_at))
                    or after.get("body") != before.get("body")
                    or after["labels"] != before["labels"]
                    or after.get("comments") != comments + 1):
                return False
            if outcome in OUTCOME_LABELS:
                self.api.flag_and_withdraw(after, outcome)
                return True
            closed = self.api.close(number)
            if (not isinstance(closed, dict) or closed.get("state") != "closed"
                    or closed.get("id") != item["id"]):
                raise ValueError("Close was not confirmed")
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            if outcome in OUTCOME_LABELS:
                raise RuntimeError("Summary posted but issue labels were not confirmed. Check GitHub.") from None
            raise RuntimeError("Summary posted but issue close was not confirmed. Check GitHub.") from None
        return True

    def finish(self, item: dict, outcome: str, *, publish=False, summary=None) -> bool:
        if outcome not in ("done", "cancelled", *OUTCOME_LABELS):
            raise ValueError("Unknown outcome")
        with self._lock:
            if self._state["active"] != item:
                return False
            if not publish or outcome == "cancelled" or (outcome != "done" and not item.get("running")):
                self._latch()
                return False
            before = self._check(item)
            if before is None:
                return False
            try:
                return self._publish(item, before, summary, outcome)
            finally:
                # A failed or uncertain write must never trigger a replay.
                self._latch()
