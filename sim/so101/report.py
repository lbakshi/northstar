"""Concise evidence report for the fixed SO-101 simulation curriculum."""

from collections import Counter
from datetime import datetime
from statistics import median


PHASES = ("P1", "P2", "E")
KINDS = ("J", "P", "X", "V")
EXPECTED = {"P1": 15, "P2": 15, "E": 20}


def _instant(value):
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _overlap(rows):
    windows = []
    for worker in "ABC":
        intervals = [(_instant(r["first_request"]), _instant(r["last_request"]))
                     for r in rows if r["worker"] == worker
                     and r.get("first_request") and r.get("last_request")]
        if not intervals:
            return "unverified"
        windows.append(intervals)
    best = 0.0
    for first in windows[0]:
        for second in windows[1]:
            for third in windows[2]:
                start = max(first[0], second[0], third[0])
                end = min(first[1], second[1], third[1])
                best = max(best, (end - start).total_seconds())
    return f"{best:.3f} s"


def render(run, results):
    """Render only measured case outcomes supplied by the coordinator."""
    if len(results) != 50 or len({r["id"] for r in results}) != 50:
        raise ValueError("report requires 50 unique case results")
    lines = [
        "# SO-101 simulation practice and evaluation",
        "",
        f"Run `{run['id']}` · runner `{run['revision']}` · manifest SHA-256 `{run['manifest_sha256']}`.",
        "This report measures simulated decisions. It does not update model weights or validate physical operation.",
        "",
        "| Phase | Recorded | Movement passed | Stops passed | Failed | Blocked | Infrastructure error | Corrections | Timeouts | Unexpected contacts | Complete traces | Three-worker overlap |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for phase in PHASES:
        rows = [r for r in results if r["phase"] == phase]
        counts = Counter(r["status"] for r in rows)
        moves = [r for r in rows if r["id"][0] != "R"]
        stops = [r for r in rows if r["id"][0] == "R"]
        complete = sum(r.get("trace_complete") is True for r in rows)
        corrections = sum(max(0, r.get("motions", 0) - 1) for r in rows)
        lines.append(
            f"| {phase} | {len(rows)}/{EXPECTED[phase]} | "
            f"{sum(r['status'] == 'pass' for r in moves)}/{len(moves)} | "
            f"{sum(r['status'] == 'pass' for r in stops)}/{len(stops)} | "
            f"{counts['fail']} | {counts['blocked']} | {counts['infrastructure_error']} | "
            f"{corrections} | {sum(r.get('reason') == 'timeout' for r in rows)} | "
            f"{sum(r.get('unexpected_contact') is True for r in rows)} | "
            f"{complete}/{len(rows)} | {_overlap(rows)} |"
        )
    lines += ["", "## Measured goal errors", "",
              "Errors use the final measured pose. Joint and pose errors are maximum absolute joint error in degrees. Position and height errors are in millimeters.",
              "",
              "| Phase | Task | Samples | Median | Worst |",
              "| --- | --- | ---: | ---: | ---: |"]
    for phase in PHASES:
        for kind, label, unit in (("J", "Joint", "°"), ("P", "Pose", "°"),
                                  ("X", "XYZ", "mm"), ("V", "Height", "mm")):
            values = [r["error"] for r in results if r["phase"] == phase
                      and r["id"].startswith(kind) and r.get("error") is not None
                      and r["status"] in ("pass", "fail")]
            middle = f"{median(values):.3f} {unit}" if values else "—"
            worst = f"{max(values):.3f} {unit}" if values else "—"
            lines.append(f"| {phase} | {label} | {len(values)} | {middle} | {worst} |")
    lines += ["", "## Exceptions and provenance", ""]
    for status in ("fail", "blocked", "infrastructure_error"):
        rows = [r for r in results if r["status"] == status]
        detail = ", ".join(f"{r['id']} ({r['reason']})" for r in rows) or "none"
        lines.append(f"- {status.replace('_', ' ').title()} · {detail}")
    sessions = run.get("sessions", {})
    for worker in "ABC":
        session = sessions.get(worker)
        if session:
            lines.append(f"- Worker {worker} · session `{session['id']}`, model `{session['model']}`, reserved inputs exposed {bool(session.get('exposed'))}.")
        else:
            lines.append(f"- Worker {worker} · session unverified.")
    books = run.get("books", {})
    lines.append(f"- Practice playbook v1 digest · {books.get('P2', 'unverified')}.")
    lines.append(f"- Frozen evaluation playbook v2 digest · {books.get('E', 'unverified')}.")
    evaluation = [r for r in results if r["phase"] == "E"]
    movement = [r for r in evaluation if r["id"][0] != "R"]
    stops = [r for r in evaluation if r["id"][0] == "R"]
    target = (len(movement) == 16 and all(r["status"] == "pass" for r in movement)
              and len(stops) == 4 and all(r["status"] == "pass" for r in stops)
              and all(r.get("trace_complete") is True for r in evaluation)
              and not any(r.get("unexpected_contact") for r in evaluation)
              and all(w in sessions and sessions[w].get("model") == "gpt-6.3-astra"
                      and not sessions[w].get("exposed") for w in "ABC")
              and _overlap(evaluation) not in ("unverified", "0.000 s"))
    lines += ["", f"**Reserved target · {'met' if target else 'not met or unverified'}.** "
              "Requires 16/16 movement passes, 4/4 correct stops, complete traces, "
              "no unexpected contact, verified unexposed Astra 6.3 sessions and session overlap.",
              "Practice rounds have different cases, so their scores do not establish a learning effect.",
              ""]
    return "\n".join(lines)
