"""Install the per-user named tunnel connector."""

import os
from pathlib import Path
import plistlib
import shutil
import subprocess

LABEL = "com.northstar.skydive.connector"
HOME = Path.home() / "Library/Application Support/Skydive"


def install():
    os.umask(0o077)
    token = HOME / "bench.token"
    binary = shutil.which("cloudflared")
    if not binary or not token.is_file() or token.is_symlink() or token.stat().st_mode & 0o077:
        raise SystemExit("Install cloudflared and provision an owner-only bench.token")
    agent = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
    with agent.open("xb") as stream:
        plistlib.dump(
            dict(
                Label=LABEL,
                ProgramArguments=[binary, "tunnel", "--no-autoupdate", "run", "--token-file", str(token)],
                KeepAlive=True,
                RunAtLoad=True,
                StandardErrorPath=str(HOME / "connector.log"),
            ),
            stream,
        )
    subprocess.run(
        ["launchctl", "bootstrap", f"gui/{os.getuid()}", str(agent)], check=True
    )


if __name__ == "__main__":
    install()
