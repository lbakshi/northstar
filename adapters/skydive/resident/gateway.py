"""Run the reviewed Skydive bridge on loopback with one local serial owner."""
import json
import os
from pathlib import Path
import socketserver
import subprocess
import sys
import threading

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"
SOCKET = ROOT / "portal.sock"


def controller(_address):
    # Never fall back to SSH or a different device.
    return subprocess.Popen(
        ["/usr/bin/python3", "-Bu", str(ROOT / "held.py")],
        cwd=ROOT / "controller", stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    )


class Portal(socketserver.StreamRequestHandler):
    """Private SSH forward for the existing authenticated Mac gateway."""

    def handle(self):
        self.connection.settimeout(3)
        link = self.server.link
        request = json.loads(self.rfile.readline(4096))
        if request == "feed":
            previous = None
            while True:
                with link.updated:
                    if not link.updated.wait_for(lambda: link.sample is not previous, 3):
                        return
                    previous = link.sample
                if previous:
                    self.wfile.write(json.dumps(previous).encode() + b"\n")
        elif isinstance(request, dict):
            scope, window = request["client"]
            if scope not in ("local", "peer") or not isinstance(window, str):
                return
            try:
                result = link.command(request["message"], ("peer" if scope=="peer" else "local", "mac-"+window if window else ""))
                response = {"result": result}
            except (ValueError, KeyError, TypeError, OSError) as exc:
                response = {"error": str(exc)}
            self.wfile.write(json.dumps(response).encode() + b"\n")


def main():
    os.umask(0o077)
    sys.path.insert(0, str(ROOT / "runtime/adapters/skydive"))
    import server
    import stream  # fail before acquiring hardware if WebSockets are unavailable

    config = json.loads((SITE / "config").read_text())
    assert config["profile"] == server.PROFILE and config["physical"]
    server.CONFIG = dict(config, streaming=True, peer=False, pi=True)
    server.FILES = {"/": SITE / "index.html", "/app.js": SITE / "app.js",
                    "/three.core.js": SITE / "three.core.js"}
    server.bridge.connect = controller
    os.environ["SKYDIVE_ADDRESSES"] = "loopback"
    server.LINK = server.bridge.Bridge(True, server.valid, server.PROFILE["arm_id"])
    with server.ThreadingHTTPServer(("127.0.0.1", 18765), server.Handler) as http:
        if sys.argv[1:] == ["--check"]:
            return
        if sys.argv[1:]:
            raise SystemExit("unexpected arguments")
        SOCKET.unlink(missing_ok=True)
        with socketserver.ThreadingUnixStreamServer(str(SOCKET), Portal) as remote:
            remote.link = server.LINK
            threading.Thread(target=remote.serve_forever, daemon=True).start()
            threading.Thread(target=server.LINK.run, daemon=True).start()
            http.serve_forever()


if __name__ == "__main__":
    main()
