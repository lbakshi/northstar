"""Renew the fixed Worker route while this Mac's authenticated portal is up."""

import json
import re
from pathlib import Path
from urllib import request
from urllib.error import HTTPError


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def renew(home):
    private = home / "worker.json"
    if private.stat().st_mode & 0o077 or private.is_symlink():
        raise PermissionError("Worker configuration must be private")
    settings = json.loads(private.read_text())
    public = settings["url"]
    if not re.fullmatch(r"https://skydive\.[a-z0-9-]+\.workers\.dev", public):
        raise ValueError("Invalid public origin")
    with (home / "peer-access.txt").open() as f:
        origin = f.readline().strip()
    if not re.fullmatch(r"https://[a-z0-9-]+\.trycloudflare\.com", origin):
        raise ValueError("Expected an authenticated Quick Tunnel")
    client = request.build_opener(NoRedirect)
    client.addheaders = [("User-Agent", "Northstar-Skydive-Gateway/1.0")]
    with client.open("http://127.0.0.1:8765/", timeout=5) as local:
        if not local.headers.get("X-Skydive-Revision"):
            raise ValueError("Installed portal unavailable")
    try:
        client.open(origin + "/config", timeout=10).close()
    except HTTPError as error:
        if (
            error.code != 401
            or error.headers.get("WWW-Authenticate") != 'Basic realm="Skydive"'
        ):
            raise
    else:
        raise ValueError("Peer gateway must require authentication")
    update = request.Request(
        public + "/_gateway",
        method="POST",
        headers={
            "X-Skydive-Registration": settings["secret"],
            "X-Skydive-Origin": origin,
        },
    )
    with client.open(update, timeout=10) as result:
        if result.read(32) != b"Registered":
            raise ValueError("Worker registration failed")


if __name__ == "__main__":
    renew(Path(__file__).resolve().parent)
