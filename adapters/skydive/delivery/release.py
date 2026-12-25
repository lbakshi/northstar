"""Pull reviewed static files only. Installed outside the development checkout."""

import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import urllib.request

REPO = "lbakshi/northstar"
REPO_ID = 1506280998
WORKFLOW = 467477033
PATH = ".github/workflows/skydive.yml"
ENVIRONMENT = 32072749848
REVIEWERS = frozenset({42747310, 38051882})  # lbakshi, joshuawyadao
ASSETS = ("index.html", "app.js")
HOME = Path(__file__).resolve().parent
LIMIT = 2 * 1024 * 1024


def fetch(url):
    with urllib.request.urlopen(url, timeout=12) as response:
        data = response.read(LIMIT + 1)
        if not data or len(data) > LIMIT:
            raise ValueError("Empty or oversized response")
        return data


def api(path):
    return json.loads(fetch(f"https://api.github.com/repos/{REPO}/actions/{path}"))


def raw(sha, path):
    return fetch(f"https://raw.githubusercontent.com/{REPO}/{sha}/{path}")


def eligible(run, previous):
    return (
        run["workflow_id"] == WORKFLOW
        and run["path"] == PATH
        and run["repository"]["id"] == REPO_ID
        and run["head_repository"]["id"] == REPO_ID
        and run["head_branch"] == "main"
        and run["event"] in ("push", "workflow_dispatch")
        and run["status"] == "completed"
        and run["conclusion"] == "success"
        and run["run_number"] > previous
        and run["run_attempt"] == 1
        and bool(re.fullmatch("[0-9a-f]{40}", run["head_sha"]))
    )


def reviewed(reviews):
    return any(
        review["state"].lower() == "approved"
        and review["user"]["id"] in REVIEWERS
        and any(
            env["id"] == ENVIRONMENT and env["name"] == "skydive-production"
            for env in review["environments"]
        )
        for review in reviews
    )


def activate(home, sha, number, files):
    if set(files) != set(ASSETS) or not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("Unexpected release contents")
    if files["index.html"].count(b'src="app.js"') != 1:
        raise ValueError("Expected one website entry point")
    for name, data in files.items():
        if not 0 < len(data) <= LIMIT:
            raise ValueError(name)
        data.decode("utf-8")
    releases = home / "releases"
    releases.mkdir(exist_ok=True)
    target = releases / sha
    with tempfile.TemporaryDirectory(dir=home) as tmp:
        stage = Path(tmp) / "site"
        stage.mkdir()
        for name, data in files.items():
            (stage / name).write_bytes(data)
        if not target.exists():
            stage.rename(target)
        elif any((target / n).read_bytes() != files[n] for n in ASSETS):
            raise ValueError("Release changed on disk")
        state = dict(
            sha=sha,
            number=number,
            hashes={n: hashlib.sha256(data).hexdigest() for n, data in files.items()},
        )
        pointer = Path(tmp) / "current"
        pointer.write_text(json.dumps(state))
        active = home / "current"
        if active.exists():
            previous = Path(tmp) / "previous"
            previous.write_bytes(active.read_bytes())
            previous.replace(home / "previous")
        pointer.replace(active)
    print("Activated", sha, "run number", number, flush=True)


def rollback(home):
    if not (home / "PAUSE").exists():
        raise ValueError("Pause updates before rolling back")
    old = json.loads((home / "previous").read_text())
    current = json.loads((home / "current").read_text())
    files = {n: (home / "releases" / old["sha"] / n).read_bytes() for n in ASSETS}
    if any(
        hashlib.sha256(data).hexdigest() != old["hashes"][n]
        for n, data in files.items()
    ):
        raise ValueError("Previous release changed on disk")
    # Keep the high-water mark so the rejected version cannot be picked up again.
    activate(home, old["sha"], current["number"], files)


def poll(home):
    if (home / "PAUSE").exists():
        return
    previous = json.loads((home / "current").read_text())["number"]
    runs = api(f"workflows/{WORKFLOW}/runs?branch=main&status=success&per_page=10")
    candidates = [r for r in runs["workflow_runs"] if eligible(r, previous)]
    if not candidates:
        return
    run = max(candidates, key=lambda r: r["run_number"])
    sha = run["head_sha"]
    if not reviewed(api(f"runs/{run['id']}/approvals")):
        raise ValueError("Required reviewer approval missing")
    if raw(sha, PATH) != (home / "trusted.yml").read_bytes():
        raise ValueError("Workflow changed. Review and repin locally.")
    files = {name: raw(sha, "adapters/skydive/" + name) for name in ASSETS}
    if not (home / "PAUSE").exists():
        activate(home, sha, run["run_number"], files)


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] == ["rollback"]:
        rollback(HOME)
    elif len(sys.argv) == 1:
        poll(HOME)
    else:
        raise SystemExit(
            "Use no arguments to poll or rollback to restore the previous site"
        )
