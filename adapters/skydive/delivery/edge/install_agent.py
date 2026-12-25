"""Install the per-user route heartbeat after provisioning the Worker secret."""

import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys

LABEL = "com.northstar.skydive.edge"
HOME = Path.home() / "Library/Application Support/Skydive"


def install():
    os.umask(0o077)
    if not (HOME / "worker.json").is_file():
        raise SystemExit("Provision worker.json locally before enabling the route")
    script = HOME / "renew.py"
    shutil.copyfile(Path(__file__).with_name("renew.py"), script)
    agent = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
    with agent.open("xb") as stream:
        plistlib.dump(
            dict(
                Label=LABEL,
                ProgramArguments=[sys.executable, "-I", str(script)],
                StartInterval=45,
                RunAtLoad=True,
                StandardErrorPath=str(HOME / "route-errors.log"),
            ),
            stream,
        )
    subprocess.run(
        ["launchctl", "bootstrap", f"gui/{os.getuid()}", str(agent)], check=True
    )


if __name__ == "__main__":
    install()
