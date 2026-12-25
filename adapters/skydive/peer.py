"""Ephemeral authenticated HTTPS endpoint. The ordinary portal stays loopback-only."""

import base64
import hmac
import tempfile
from pathlib import Path
import re
import secrets
import subprocess
import threading
import time
from http.server import ThreadingHTTPServer

if __package__:
    from . import signin
else:
    import signin

ACCESS = Path(__file__).resolve().parent / "Saved/peer-access.txt"


def gateway_handler(handler, hostname, password):
    sessions = signin.Sessions(password)
    expected = b"Basic " + base64.b64encode(("peer:" + password).encode())

    class Peer(handler):
        remote = True

        def local_host(self):
            return self.headers.get("Host") == hostname

        def origin(self):
            return "https://" + hostname

        def secure(self):
            return ACCESS.is_file() and self.headers.get("X-Forwarded-Proto") == "https"

        def stream_allowed(self):
            return (
                self.secure()
                and self.local_host()
                and (
                    sessions.valid(self)
                    or self.basic_authenticated()
                )
            )

        def basic_authenticated(self):
            """Scene publishing requires the runner credential, not a viewer cookie."""
            return (
                self.secure()
                and self.local_host()
                and hmac.compare_digest(
                    self.headers.get("Authorization", "").encode(), expected
                )
            )

        def authenticated(self):
            if not self.secure() or not self.local_host():
                self.send_error(403)
                return False
            if not self.stream_allowed():
                if (
                    self.command == "GET"
                    and self.path == "/"
                    and "text/html" in self.headers.get("Accept", "")
                ):
                    return sessions.page(self, signin.LOGIN)
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="Skydive"')
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return False
            return True

        def do_GET(self):
            if (
                self.path in ("/login", "/logout")
                and self.secure()
                and self.local_host()
            ):
                return sessions.page(
                    self, signin.LOGIN if self.path == "/login" else signin.LOGOUT
                )
            if self.authenticated():
                if self.path.startswith("/cutlery/"):
                    return self.send_error(404)
                super().do_GET()

        def do_POST(self):
            if (
                self.path in ("/login", "/logout")
                and self.secure()
                and self.local_host()
            ):
                return sessions.submit(self)
            if self.authenticated():
                super().do_POST()

    return Peer


def peer_password(access):
    if access.is_symlink() or access.stat().st_mode & 0o077:
        raise PermissionError("Restrict the peer file to the current user")
    _, username, password = access.read_text().splitlines()
    if username != "peer" or not re.fullmatch("[A-Za-z0-9_-]{32,}", password):
        raise ValueError("Invalid peer login")
    return password


def launch(handler, reuse=False):
    password = (
        peer_password(ACCESS)
        if reuse and ACCESS.exists()
        else secrets.token_urlsafe(24)
    )
    ACCESS.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not reuse:
        ACCESS.unlink(missing_ok=True)

    delay = 2
    while True:
        start = time.monotonic()
        try:
            run_tunnel(handler, password)
        except OSError:
            if not reuse:
                raise
        finally:
            if not reuse:
                ACCESS.unlink(missing_ok=True)
        if not reuse:
            return
        if time.monotonic() - start >= 60:
            delay = 2
        print(f"Replacing Quick Tunnel in {delay}s", flush=True)
        time.sleep(delay)
        delay = min(delay * 2, 60)
        # Never recreate access after the operator revokes a published login.
        if not ACCESS.exists():
            return
        password = peer_password(ACCESS)


def run_tunnel(handler, password):
    """One connector lifetime. Never restart the portal or its serial owner."""
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as gateway:
        proc = subprocess.Popen(
            [
                "cloudflared",
                "tunnel",
                "--no-autoupdate",
                "--protocol",
                "http2",
                "--url",
                f"http://127.0.0.1:{gateway.server_port}",
            ],
            stderr=subprocess.PIPE,
            text=True,
        )
        hostname = ""
        serving = False
        try:
            for line in proc.stderr:
                # An expired Quick Tunnel ID can keep reconnecting forever
                # without exiting or ever receiving a new hostname.
                if "Unauthorized: Tunnel not found" in line:
                    print("Cloudflare discarded Quick Tunnel", flush=True)
                    break
                match = re.search(r"https://([a-z0-9-]+\.trycloudflare\.com)\b", line)
                if match and not hostname:
                    hostname = match.group(1)
                    gateway.RequestHandlerClass = gateway_handler(
                        handler, hostname, password
                    )
                    with tempfile.TemporaryDirectory(dir=ACCESS.parent) as tmp:
                        path = Path(tmp) / "peer-access.txt"
                        path.touch(mode=0o600)
                        path.write_text(f"https://{hostname}\npeer\n{password}\n")
                        path.replace(ACCESS)
                    threading.Thread(target=gateway.serve_forever, daemon=True).start()
                    serving = True
                    print("Peer URL https://" + hostname, flush=True)
                elif "ERR" in line:
                    print(line.strip(), flush=True)
        finally:
            if serving:
                gateway.shutdown()
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            proc.stderr.close()
