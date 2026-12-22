"""Durable, capture-backed physical lessons. Never open a device from this module."""

import hashlib
import json
from pathlib import Path
import re
import tempfile

from . import so101, so101_evidence, so101_publish as pub


ROOT = Path(__file__).resolve().parents[2]
REVIEW_FIELDS = {"setup", "finding", "limitation", "next_check"}


def _save(path, value):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
        json.dump(value, tmp, indent=2, allow_nan=False, ensure_ascii=False)
        tmp.write("\n")
    Path(tmp.name).replace(path)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _checked_review(review):
    # Only deliberately authored, short, plain text is eligible. Never ingest a
    # transcript, command, arbitrary Markdown, file attachment or exception.
    if type(review) is not dict or set(review) != REVIEW_FIELDS:
        raise ValueError("Expected setup, finding, limitation and next_check")
    for key, line in review.items():
        if (type(line) is not str or not line.strip()
                or not re.fullmatch(r"[\w .,()'’°±%+−–-]{1,320}", line)
                or re.search(r"(?i)\b(password|secret|token|authorization|bearer|api[ _-]?key)\b"
                             r"|[\w-]{32,}|\b(?:\d{1,3}\.){3}\d{1,3}\b|\w+\.[a-z]{2,}\b", line)):
            raise ValueError(f"Use a short public plain-text sentence for {key}")
    return review


def _record(folder, arm):
    record = so101.load(folder / "training.json")
    capture = so101.load(folder / "capture.json")
    if (not re.fullmatch(r"[a-f0-9]{40}|unknown", record["revision"])
            or record["capture_sha256"] != _digest(capture)):
        raise ValueError("Training record or capture changed")
    derived = so101_evidence.describe(capture, arm)
    if derived != record["description"]:
        raise ValueError("Training evidence needs reconciliation")
    return record, so101.check_record(capture, arm), derived


def _entries(record, timestamp, derived, arm, review=None):
    session = record["capture_sha256"][:20]
    key = session if review is None else session + "-" + _digest(review)[:16]
    anchor = f"so101-physical-{key}"
    motion = derived.get("kind") == "motion"
    title = ("Supervised movement" if motion else "Supported read") if review is None else "Astra follow-up"
    heading = (f'<a id="{anchor}"></a>\n\n### {timestamp:%Y-%m-%d %H:%M:%S} UTC · '
               f'{title} · {derived["outcome"]}')
    evidence = derived["evidence"]
    if review is None:
        takeaway = derived["lesson"]
        follow_up = derived["next_check"]
        detail = ("Physical movement session. " if motion else
                  "Stationary training with operator-confirmed support. ") + evidence
    else:
        source = "Original session" if motion else "Original read"
        detail = (f'[{source}](#so101-physical-{session}). '
                  f'**Reported setup** — {review["setup"]} **Finding** — {review["finding"]}')
        takeaway = f'**Interpretation** — {review["finding"]} **Limit** — {review["limitation"]}'
        follow_up = review["next_check"]
    # The arm ID and profile are project constants. Do not interpolate host metadata.
    if arm["arm_id"] != "so101-bench-01" or not re.fullmatch("[0-9a-f]{64}", arm["calibration_sha256"]):
        raise ValueError("Unexpected Northstar profile")
    provenance = (f'SO-101 `so101-bench-01` · session `{session}` · '
                  f'checkout `{record["revision"][:12]}` · calibration `{arm["calibration_sha256"][:12]}`')
    return {
        pub.LEDGER: (f"{heading}\n\n{provenance}\n\n{detail}\n\n"
                     f"**Next for the bench operator and Astra** — {follow_up} "
                     f"[Playbook lesson](docs/SO101-Practice-Playbook.md#{anchor})"),
        pub.PLAYBOOK: (f"{heading}\n\n{takeaway}\n\n{evidence}\n\n"
                       f"**Next check** — {follow_up} Historical evidence only. "
                       f"{'Further powered work requires fresh approval. ' if motion else 'Motion remains paused. '}"
                       f"[Session {session}](../ledger.md#{anchor})"),
    }


def finish(folder, arm):
    """First persist the derived lesson locally, then attempt the Git handoff."""
    capture = so101.load(folder / "capture.json")
    description = so101_evidence.describe(capture, arm)
    try:
        revision = pub.git(ROOT, "rev-parse", "HEAD")
    except pub.Pending:
        revision = "unknown"
    digest = _digest(capture)
    record = dict(capture_sha256=digest, revision=revision, description=description)
    _save(folder / "training.json", record)
    return dict(sync(folder.parent, arm), session=digest[:20])


def add_review(observations, arm, session, review):
    """Add what Astra learned beyond the measurements, tied to one local run."""
    _checked_review(review)
    if not re.fullmatch("[a-f0-9]{20}", session):
        raise ValueError("Expected a training session ID")
    matches = [p.parent for p in observations.glob("*/training.json")
               if so101.load(p)["capture_sha256"][:20] == session]
    if len(matches) != 1:
        raise ValueError("Expected one matching local training session")
    folder = matches[0]
    _record(folder, arm)
    path = folder / f"review-{_digest(review)}.json"
    if not path.exists():
        _save(path, review)
    return dict(sync(observations, arm), session=session)


def sync(observations, arm):
    """Retry only explicit training records. Never infer training from a raw log."""
    pairs = {}
    blocked = 0
    for metadata in sorted(observations.glob("*/training.json")):
        folder = metadata.parent
        paths = [metadata, *sorted(folder.glob("review-*.json"))]
        pending = [p for p in paths if not p.with_suffix(".published").exists()]
        if not pending:
            continue
        try:
            record, timestamp, derived = _record(folder, arm)
            for path in pending:
                review = None
                if path != metadata:
                    review = _checked_review(so101.load(path))
                    if path.stem != "review-" + _digest(review):
                        raise ValueError("Review changed after saving")
                pairs[path] = _entries(record, timestamp, derived, arm, review)
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            blocked += 1
    result = dict(state="up-to-date", updates=0, motion_permitted=False)
    if pairs:
        try:
            try:
                publication = pub.publish(ROOT, pairs.values())
            except pub.RemoteAdvanced:
                # Rebuild once on the winner's commit. Never repeat the hardware read.
                publication = pub.publish(ROOT, pairs.values())
            for path in pairs:
                _save(path.with_suffix(".published"), publication)
            result.update(publication, state="published", updates=len(pairs))
        except (pub.Pending, OSError, ValueError) as exc:
            reason = str(exc) if isinstance(exc, pub.Pending) else "Local files need inspection."
            result.update(state="pending", reason=reason)
    if blocked:
        result.update(state="pending", blocked=blocked,
                      reason="A local record failed validation. Inspect the saved training folders.")
    if result["state"] == "pending":
        result["retry"] = "python3 -m adapters.hardware.so101 sync-lessons"
    return result
