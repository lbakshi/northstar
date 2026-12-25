"""Renew the fixed Worker route while this Mac's authenticated portal is up."""

import ipaddress
import socket
import subprocess
import json
import re
from pathlib import Path
from urllib import request
from urllib.error import HTTPError, URLError


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def check_tunnel_dns(origin):
    # Only the public, unauthenticated challenge probe uses this fallback.
    # Keep the original hostname for TLS and never follow a redirect.
    host = origin.removeprefix("https://")
    answers = [
        set(
            subprocess.check_output(
                ["/usr/bin/dig", "+short", "+time=2", "+tries=1", resolver, host, "A"],
                text=True,
                timeout=4,
            ).splitlines()
        )
        for resolver in ("@1.1.1.1", "@8.8.8.8")
    ]
    for address in sorted(answers[0] & answers[1]):
        if not ipaddress.IPv4Address(address).is_global:
            continue
        result = subprocess.check_output(
            [
                "/usr/bin/curl",
                "-q",
                "-sS",
                "--max-time",
                "10",
                "--resolve",
                f"{host}:443:{address}",
                "-o",
                "/dev/null",
                "-w",
                "%{http_code} %header{www-authenticate}",
                origin + "/config",
            ],
            text=True,
        )
        if result == '401 Basic realm="Skydive"':
            return
        raise ValueError("Peer gateway must require authentication")
    raise ValueError("No matching public tunnel address")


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
    except URLError as error:
        if not isinstance(error.reason, socket.gaierror):
            raise
        check_tunnel_dns(origin)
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
