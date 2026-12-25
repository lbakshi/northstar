"""One-time local setup for the existing Mac. Never run from Actions."""

import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys

from release import ASSETS, PATH, activate

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BASE = "8bca678fd43c90ba711814d5224d3af6da8c8176"
TRUST = "74942c5082c37ca0bd2eacdaecafc63804482fe3"
HOME = Path.home() / "Library/Application Support/Skydive"
LABEL = "com.northstar.skydive.website"


def blob(rev, name):
    return subprocess.check_output(["git", "show", f"{rev}:{name}"], cwd=ROOT)


def install():
    os.umask(0o077)
    HOME.mkdir()
    runtime = HOME / "runtime"
    runtime.mkdir()
    archive = subprocess.check_output(
        [
            "git",
            "archive",
            BASE,
            "adapters/skydive",
            "adapters/hardware/so101*.py",
            "adapters/hardware/so101-northstar-v1.json",
            "adapters/hardware/whoosh-v2.json",
            "docs/so101/northstar-2026-12-21.reference.json",
            "interfaces/commands/so101.py",
            "sim/skyarm/upstream",
            "sim/so101/twin/bench-v1.json",
        ],
        cwd=ROOT,
    )
    subprocess.run(["tar", "-xf", "-"], cwd=runtime, input=archive, check=True)
    portal = runtime / "adapters/skydive"
    subprocess.run(
        ["npm", "ci", "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund"],
        cwd=portal,
        check=True,
    )
    for name in ("peer.py", "signin.py"):
        shutil.copyfile(HERE.parent / name, portal / name)
    for name in ("release.py", "serve.py", "tunnel.py"):
        shutil.copyfile(HERE / name, HOME / name)
    (HOME / "trusted.yml").write_bytes(blob(TRUST, PATH))
    activate(HOME, BASE, 0, {n: (portal / n).read_bytes() for n in ASSETS})
    agent = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
    with agent.open("xb") as f:
        plistlib.dump(
            dict(
                Label=LABEL,
                ProgramArguments=[sys.executable, "-I", str(HOME / "release.py")],
                StartInterval=180,
                RunAtLoad=True,
                StandardOutPath=str(HOME / "updates.log"),
                StandardErrorPath=str(HOME / "errors.log"),
            ),
            f,
        )
    subprocess.run(
        ["launchctl", "bootstrap", f"gui/{os.getuid()}", str(agent)], check=True
    )


if __name__ == "__main__":
    install()
