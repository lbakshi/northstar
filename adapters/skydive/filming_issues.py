"""Small GitHub label mirror for trusted filming issues on either Mac.

Labels are shared status, not a lock: GitHub does not offer a conditional label write.
"""

from .issues import GhIssueAPI, OUTCOME_LABELS, RUNNING, _candidate, _valid_snapshot


class FilmingIssues(GhIssueAPI):
    def snapshot(self, issue):
        item = _candidate(issue, self)
        if item is not None:
            item.setdefault("running", False)
        return item

    def snapshots(self):
        """Return the sole running issue and all other eligible issues, oldest first."""
        rows = self.list()
        ordered = []
        seen = set()
        for row in rows:
            item = self.snapshot(row)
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
        if not _valid_snapshot(item, running=running):
            raise ValueError("Invalid issue snapshot")
        expected = dict(item, running=item.get("running", False))
        fresh = self.snapshot(self.get(expected["number"]))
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
        issue = self.get(fresh["number"])
        changed = self.snapshot(issue)
        if (changed is None or changed.get("running") is not True
                or any(changed[key] != fresh[key]
                       for key in ("number", "id", "author_id", "goal"))):
            raise RuntimeError("Issue reservation was not confirmed")
        for label in OUTCOME_LABELS.values():
            if any(entry["name"] == label for entry in issue["labels"]):
                issue = self._change_outcome_label(issue, label, add=False)
                changed = self.snapshot(issue)
        active, _ = self.snapshots()
        if active != changed:
            raise RuntimeError("Issue reservation was not exclusive")
        return changed

    def withdraw(self, item):
        fresh = self._fresh(item, running=item.get("running", False))
        self._remove_queue_labels(fresh)

    def release(self, item):
        fresh = self._fresh(item, running=True)
        self._call(f"issues/{fresh['number']}/labels/{RUNNING}", method="DELETE")
