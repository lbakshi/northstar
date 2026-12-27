"""Keep the pinned Mac website and authentication, delegate to the Pi over SSH."""
import json
import os
from pathlib import Path
import runpy
import socket
import sys
import threading
import time

HOME = Path.home() / "Library/Application Support/Skydive"
SOCK = HOME / "resident.sock"


def connect():
    sock = socket.socket(socket.AF_UNIX)
    sock.settimeout(2)
    sock.connect(str(SOCK))
    return sock


class Remote:
    def __init__(self, enabled, validate, identity):
        server.CONFIG["ownership"] = True
        self.updated = threading.Condition()
        self.sample = None
        self.validate = validate
        self.identity = identity
        self.status = "Waiting for Pi-local Skydive"

    def run(self):
        while True:
            try:
                with connect() as sock, sock.makefile("rb") as incoming:
                    sock.sendall(b'"feed"\n')
                    for line in incoming:
                        sample = json.loads(line)
                        if sample["id"] != self.identity or not self.validate(sample["row"]):
                            break
                        with self.updated:
                            self.sample = sample
                            self.status = "Connected to Pi-local Skydive"
                            self.updated.notify_all()
            except (OSError, ValueError, KeyError):
                pass
            with self.updated:
                self.sample = None
                self.status = "Waiting for Pi-local Skydive"
            time.sleep(1)

    def command(self, msg, client=None):
        if not client or client[0] not in ("local", "peer"):
            raise ValueError("Missing client")
        return rpc(message=msg, client=client, **identity(client[0]=="peer"))


def identity(remote):
    if not remote:
        return dict(role="admin")
    token = getattr(context, "session", None)
    return dict(role="guest", session=token) if token else dict(role="peer")


def rpc(**request):
    # One connection per request. Never replay a command after a disconnect.
    try:
        with connect() as sock, sock.makefile("rb") as incoming:
            sock.sendall(json.dumps(request).encode()+b"\n")
            reply = json.loads(incoming.readline(4096))
    except (OSError, ValueError) as exc:
        raise ValueError("Pi reply unavailable · recheck measured state") from exc
    if "error" in reply:
        raise ValueError(reply["error"])
    return reply["result"]


if __name__ == "__main__":
    os.umask(0o077)
    sys.path.insert(0, str(HOME / "runtime/adapters/skydive"))
    sys.path.insert(0, str(HOME))
    import bridge, server, peer
    from guest import context, gateway
    from ownership import access_post
    original = peer.gateway_handler

    class Console(server.Handler):
        def do_POST(self):
            if self.path == "/ownership":
                return access_post(self, lambda data: rpc(access=data, **identity(self.remote)))
            super().do_POST()

    server.Handler = Console
    peer.gateway_handler = lambda *args: gateway(original(*args), rpc)
    bridge.Bridge = Remote
    runpy.run_path(str(HOME / "serve.py"), run_name="__main__")
