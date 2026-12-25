"""Run a pinned copy of the bridge with versioned website responses."""

from pathlib import Path
import json
import os
import re
import sys

HOME = Path(__file__).resolve().parent
PORTAL = HOME / "runtime/adapters/skydive"


def website(home, path):
    match = re.fullmatch(r"/app\.js\?revision=([a-f0-9]{40})", path)
    if path not in ("/", "/app.js") and not match:
        return None
    sha = match[1] if match else json.loads((home / "current").read_text())["sha"]
    if not re.fullmatch("[a-f0-9]{40}", sha):
        raise ValueError("Invalid active revision")
    release = home / "releases" / sha
    if path == "/":
        html = (release / "index.html").read_bytes()
        return (
            sha,
            "text/html",
            html.replace(b'src="app.js"', f'src="app.js?revision={sha}"'.encode()),
        )
    return sha, "text/javascript", (release / "app.js").read_bytes()


if __name__ == "__main__":
    os.umask(0o077)
    sys.path.insert(0, str(PORTAL))
    import server
    import threading
    import peer
    import signal

    peer.ACCESS = HOME / "peer-access.txt"

    class Published(server.Handler):
        def do_GET(self):
            if not self.local_host():
                return self.send_error(403)
            try:
                result = website(HOME, self.path)
            except (OSError, ValueError, KeyError):
                return self.send_error(404)
            if result is None:
                return super().do_GET()
            sha, mime, payload = result
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("X-Skydive-Revision", sha)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            if self.path == "/":
                stream = self.origin().replace("http", "ws", 1)
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
                    "form-action 'none'; style-src 'unsafe-inline'; img-src 'self' data: blob:; "
                    "script-src 'self' 'sha256-p9ruqrrvUoHk8B1W8x6/urtDxl5eLM2f53RCknrG03c='; "
                    f"connect-src 'self' {stream}",
                )
                self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(payload)

    scout = json.loads((PORTAL.parent / "hardware/whoosh-v2.json").read_text())
    server.CONFIG = dict(
        profile=server.PROFILE,
        links=server.geometry(),
        frames=[],
        practice_only=False,
        scout={k: scout[k] for k in ("vehicle_id", "craft_name", "board", "revision")},
        pi=True,
        physical=True,
        streaming=True,
    )
    server.LINK = server.bridge.Bridge(True, server.valid, server.PROFILE["arm_id"])
    with server.ThreadingHTTPServer(("127.0.0.1", 8765), Published) as http:
        threading.Thread(target=server.LINK.run, daemon=True).start()
        if (HOME / "bench.token").is_file():
            handler = peer.gateway_handler(
                Published, "skydive.northstar-bench.workers.dev", peer.peer_password(peer.ACCESS)
            )
            with server.ThreadingHTTPServer(("127.0.0.1", 18769), handler) as gateway:
                threading.Thread(target=gateway.serve_forever, daemon=True).start()
                http.serve_forever()
        elif not (HOME / "tunnel.json").exists():
            threading.Thread(
                target=peer.launch,
                args=(Published,),
                kwargs={"reuse": True},
                daemon=True,
            ).start()
            http.serve_forever()
        else:
            sys.path.insert(0, str(HOME))
            import tunnel

            stop = threading.Event()

            def shutdown(signum, frame):
                raise SystemExit(0)

            signal.signal(signal.SIGTERM, shutdown)
            worker = threading.Thread(
                target=tunnel.launch, args=(HOME, peer, Published, stop), daemon=True
            )
            worker.start()
            try:
                http.serve_forever()
            finally:
                stop.set()
                worker.join(timeout=10)
