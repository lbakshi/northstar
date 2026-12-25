"""Local, read-only map source for an authenticated Skydive tab in Firefox."""

import argparse
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import plistlib
import secrets
import subprocess
import sys

from .astra import STATE
from .astra_peer import ORIGIN
from .environment_agent import AGENT_PATH, ROOT, _write
from .saved_scene import snapshot


ADDRESS = ("127.0.0.1", 8781)
LABEL = "com.northstar.astra.map-viewer"
LAUNCHER = "Open Skydive.html"
PAGE = Path(__file__).with_name("map_companion.html")


def launcher(authority, ticket):
    # The per-process ticket stays out of URLs, logs, the public site and Git.
    return f"""<!doctype html><meta charset="utf-8"><title>Open Skydive</title>
<meta name="referrer" content="no-referrer">
<form method="post" action="http://{authority}/">
<input type="hidden" name="ticket" value="{ticket}">
<button>Connect to the saved map on this Mac</button></form>
<script>document.forms[0].submit()</script>""".encode()


def handler(root, ticket):
    class Reader(BaseHTTPRequestHandler):
        timeout = 5

        def log_message(self, *args):
            pass

        def do_POST(self):
            revision = None
            host = "%s:%s" % self.server.server_address
            if (self.headers.get_all("Host") != [host] or
                    self.headers.get("Transfer-Encoding") is not None):
                return self.send_error(403)
            origin = self.headers.get("Origin")
            if self.path == "/":
                expected = ("ticket=" + ticket).encode()
                if (origin not in (None, "null") or
                        self.headers.get_all("Content-Length") != [str(len(expected))] or
                        not secrets.compare_digest(self.rfile.read(len(expected)), expected)):
                    return self.send_error(403)
                nonce = secrets.token_hex(16)
                payload = (PAGE.read_text().replace("{{nonce}}", nonce)
                           .replace("{{ticket}}", ticket).replace("{{origin}}", ORIGIN)).encode()
                mime = "text/html; charset=utf-8"
                policy = ("default-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
                          "form-action 'none'; connect-src 'self'; "
                          f"script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'")
            elif self.path in ("/refresh", "/watch"):
                if (origin != "http://" + host or
                        not secrets.compare_digest(self.headers.get("X-Map-Viewer", "").encode(), ticket.encode())):
                    return self.send_error(403)
                # Poll local changes only. Take the fingerprint before the
                # read so a concurrent update cannot be lost. A page reload
                # still requests a fresh authenticated replica pull.
                stamp = sorted((p.name, s.st_ino, s.st_mtime_ns, s.st_size)
                               for p in root.iterdir()
                               if p.name.startswith(("environment-", "scene-", "preview-"))
                               for s in _metadata(p))
                revision = sha256(repr(stamp).encode()).hexdigest()
                if self.path == "/watch" and self.headers.get("X-Map-Version") == revision:
                    self.send_response(204)
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return
                result = snapshot(root, refresh=self.path == "/refresh")
                if result["sync"] == "busy" or result.get("preview"):
                    # A preview is valid only while the writer holds its lock.
                    revision = None
                payload = json.dumps(result, allow_nan=False, separators=(",", ":")).encode()
                mime, policy = "application/json", "default-src 'none'; frame-ancestors 'none'"
            else:
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Cache-Control", "no-store")
            if revision:
                self.send_header("X-Map-Version", revision)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Content-Security-Policy", policy)
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(payload)

    return Reader


def _metadata(path):
    try:
        yield path.lstat()
    except FileNotFoundError:
        pass  # An atomic replace or an ending preview. Recheck next poll.


def serve(root):
    ticket = secrets.token_hex(32)
    with ThreadingHTTPServer(ADDRESS, handler(root, ticket)) as http:
        _write(root / LAUNCHER, launcher("%s:%s" % ADDRESS, ticket))
        http.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "remove", "serve"))
    args = parser.parse_args()
    os.umask(0o077)
    if STATE.is_symlink() or not STATE.is_dir() or STATE.stat().st_mode & 0o077:
        raise SystemExit("Expected a private Astra directory")
    if args.action == "serve":
        return serve(STATE)
    if sys.platform != "darwin":
        raise SystemExit("Login service requires macOS")
    agent = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
    domain = f"gui/{os.getuid()}"
    if args.action == "remove":
        subprocess.run(["launchctl", "bootout", domain, str(agent)], check=True)
        agent.unlink()
        (STATE / LAUNCHER).unlink(missing_ok=True)
        return
    if agent.exists() or (STATE / LAUNCHER).exists():
        raise SystemExit("Map viewer already installed or launcher exists")
    config = dict(Label=LABEL, RunAtLoad=True, WorkingDirectory=str(ROOT),
                  EnvironmentVariables=dict(PATH=AGENT_PATH),
                  ProgramArguments=[sys.executable, "-B", "-m", "adapters.skydive.map_companion", "serve"])
    if "NORTHSTAR_WORKSPACE" in os.environ:
        config["EnvironmentVariables"]["NORTHSTAR_WORKSPACE"] = os.environ["NORTHSTAR_WORKSPACE"]
    agent.parent.mkdir(parents=True, exist_ok=True)
    _write(agent, plistlib.dumps(config))
    try:
        subprocess.run(["launchctl", "bootstrap", domain, str(agent)], check=True)
    except BaseException:
        agent.unlink()
        raise


if __name__ == "__main__":
    main()
