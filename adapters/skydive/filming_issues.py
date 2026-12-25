"""Small GitHub label mirror for trusted filming issues on either Mac.

Labels are shared status, not a lock: GitHub does not offer a conditional label write.
"""

from .issues import GhIssueAPI, _identity


RUNNING = "astra-running"


def _snapshot(issue):
    item = _identity(issue)
    if item is None:
        return None
    labels = issue.get("labels")
    item["running"] = any(isinstance(label, dict) and label.get("name") == RUNNING
                          for label in labels)
    return item


class FilmingIssues(GhIssueAPI):
    def snapshots(self):
        """Return the sole running issue and all other eligible issues, oldest first."""
        rows = self.list()
        ordered = []
        seen = set()
        for row in rows:
            item = _snapshot(row)
            if item is None or item["id"] in seen:
                continue
            created = row.get("created_at")
            if not isinstance(created, str) or not created:
                raise ValueError("Missing issue creation time")
            ordered.append((created, item["number"], item))
            seen.add(item["id"])
        items = [item for _, _, item in sorted(ordered)]
        active = [item for item in items if item["running"]]
        if len(active) > 1:
            raise RuntimeError("Multiple filming issues are running")
        return (active[0] if active else None,
                [item for item in items if not item["running"]])

    def _fresh(self, item, *, running):
        if not isinstance(item, dict) or set(item) not in (
                {"number", "id", "author_id", "goal", "updated_at"},
                {"number", "id", "author_id", "goal", "updated_at", "running"}):
            raise ValueError("Invalid issue snapshot")
        expected = dict(item, running=item.get("running", False))
        if expected["running"] is not running or type(expected["number"]) is not int:
            raise RuntimeError("Issue state changed")
        fresh = _snapshot(self.get(expected["number"]))
        if fresh != expected:
            raise RuntimeError("Issue state changed")
        return fresh

    def reserve(self, item):
        active, _ = self.snapshots()
        if active is not None:
            raise RuntimeError("A filming issue is already running")
        fresh = self._fresh(item, running=False)
        self._call(f"issues/{fresh['number']}/labels", method="POST",
                   fields=(f"labels[]={RUNNING}",))
        changed = _snapshot(self.get(fresh["number"]))
        if (changed is None or changed.get("running") is not True
                or any(changed[key] != fresh[key]
                       for key in ("number", "id", "author_id", "goal"))):
            raise RuntimeError("Issue reservation was not confirmed")
        active, _ = self.snapshots()
        if active != changed:
            raise RuntimeError("Issue reservation was not exclusive")
        return changed

    def withdraw(self, item):
        fresh = self._fresh(item, running=item.get("running", False))
        self._call(f"issues/{fresh['number']}/labels/astra-task", method="DELETE")
        if fresh["running"]:
            # The withdrawal itself already cancels the session. Remove its
            # status marker only if the same issue has not been requeued.
            after = self.get(fresh["number"])
            names = {label["name"] for label in after["labels"]}
            if (after["id"] == fresh["id"] and after.get("state") == "open"
                    and RUNNING in names and "astra-task" not in names):
                self._call(f"issues/{fresh['number']}/labels/{RUNNING}", method="DELETE")

    def release(self, item):
        fresh = self._fresh(item, running=True)
        self._call(f"issues/{fresh['number']}/labels/{RUNNING}", method="DELETE")
