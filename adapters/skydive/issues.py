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

    def close(self, number):
        return self._call(f"issues/{number}", method="PATCH",
                          fields=("state=closed", "state_reason=completed"))


def _identity(issue):
    """Return a stable snapshot only for an eligible issue."""
    if not isinstance(issue, dict) or "pull_request" in issue:
        return None
    author = issue.get("user")
    labels = issue.get("labels")
    number, issue_id = issue.get("number"), issue.get("id")
    title, updated = issue.get("title"), issue.get("updated_at")
    if (not isinstance(author, dict) or type(author.get("id")) is not int
            or author["id"] not in TRUSTED_AUTHORS
            or type(number) is not int or number < 1
            or type(issue_id) is not int or issue_id < 1
            or issue.get("state") != "open"
            or not isinstance(labels, list)
            or not any(isinstance(label, dict) and label.get("name") == LABEL
                       for label in labels)
            or not isinstance(title, str) or not title.strip() or len(title) > 160
            or any(ord(char) < 32 or ord(char) == 127 for char in title)
            or not isinstance(updated, str) or not updated):
        return None
    item = {"number": number, "id": issue_id, "author_id": author["id"],
            "goal": title, "updated_at": updated}
    if any(isinstance(label, dict) and label.get("name") == "astra-running" for label in labels):
        item["running"] = True
    return item


class IssueQueue:
    """One active claim and durable no-retry history, for one local process."""

    def __init__(self, path: Path, api=None):
        self.path = Path(path)
        self.api = api if api is not None else GhIssueAPI()
        self._lock = threading.RLock()
        if self.path.exists():
            if self.path.is_symlink():
                raise ValueError("Issue queue path must not be a symlink")
            self._state = json.loads(self.path.read_text())
            if (not isinstance(self._state, dict)
                    or self._state.get("version") != 1
                    or not isinstance(self._state.get("seen"), list)
                    or any(type(value) is not int or value < 1
                           for value in self._state["seen"])
                    or (self._state.get("active") is not None
                        and (not isinstance(self._state["active"], dict)
                             or self._state["active"].get("id") not in self._state["seen"]))):
                raise ValueError("Invalid issue queue state")
        else:
            self._state = {"version": 1, "seen": [], "active": None}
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
            pending = []
            for issue in issues:
                item = _identity(issue)
                if item is not None and not item.get("running") and item["id"] not in seen:
                    created = issue.get("created_at")
                    if not isinstance(created, str) or not created:
                        raise RuntimeError("Issue intake unavailable: missing creation time")
                    pending.append((created, item["number"], item))
                    seen.add(item["id"])
            return [item for _, _, item in sorted(pending)]

    def seen(self, item):
        return item["id"] in self._state["seen"]

    def claim(self, item: dict) -> None:
        with self._lock:
            if self._state["active"] is not None:
                raise RuntimeError("An issue is already active")
            if not isinstance(item, dict) or type(item.get("id")) is not int:
                raise ValueError("Invalid issue snapshot")
            if item["id"] in self._state["seen"]:
                raise ValueError("Issue was already claimed")
            try:
                fresh = _identity(self.api.get(item["number"]))
            except (OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError) as error:
                raise RuntimeError("Cannot confirm issue") from error
            if fresh != item:
                raise RuntimeError("Issue changed before claim")
            self._state["seen"].append(item["id"])
            self._state["active"] = dict(item)
            self._save()

    def _check(self, item, *, raise_api=False):
        if self._state["active"] != item:
            return False
        try:
            fresh = _identity(self.api.get(item["number"]))
        except (OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError) as error:
            self._latch()
            if raise_api:
                raise RuntimeError("Issue intake unavailable") from error
            return False
        if fresh != item:
            self._latch()
            return False
        return True

    def current(self, item: dict) -> bool:
        """Fresh confirmation for an independent monitor; never writes to GitHub."""
        with self._lock:
            return self._check(item)

    def finish(self, item: dict, outcome: str, *, publish=False) -> bool:
        if outcome not in ("done", "cancelled", "stopped"):
            raise ValueError("Unknown outcome")
        with self._lock:
            if self._state["active"] != item:
                return False
            if outcome != "done" or not self._check(item):
                self._latch()
                return False
            # No publish on a stale issue. A failed write never retries automatically.
            if publish:
                try:
                    closed = self.api.close(item["number"])
                    if not isinstance(closed, dict) or closed.get("state") != "closed" or closed.get("id") != item["id"]:
                        raise ValueError("Close was not confirmed")
                except (OSError, ValueError, subprocess.SubprocessError):
                    self._latch()
                    raise RuntimeError("Issue close was not confirmed") from None
            self._latch()
            return publish
