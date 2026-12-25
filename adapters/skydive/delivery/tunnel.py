"""Named Cloudflare tunnel for the installed, authenticated peer gateway."""

import json
from pathlib import Path
import re
import subprocess
import tempfile
import threading
from uuid import UUID


def prepare(home, port):
    settings = json.loads((home / "tunnel.json").read_text())
    hostname = settings["hostname"]
    if not re.fullmatch(r"skydive\.(?:[a-z0-9-]+\.)+[a-z]{2,63}", hostname):
        raise ValueError("Expected skydive.<Cloudflare zone>")
    credentials = home / "connector.json"
    tunnel = str(UUID(json.loads(credentials.read_text())["TunnelID"]))
    if settings["id"] != tunnel:
        raise ValueError("Wrong tunnel credentials")
    access = home / "peer-access.txt"
    for file in (credentials, access):
        if file.is_symlink() or file.stat().st_mode & 0o077:
            raise PermissionError("Restrict " + file.name + " to the current user")
    url, username, password = access.read_text().splitlines()
    if username != "peer" or not re.fullmatch("[A-Za-z0-9_-]{32,}", password):
        raise ValueError("Missing peer credential")
    config = {
        "tunnel": tunnel,
        "credentials-file": str(credentials),
        "protocol": "http2",
        "ingress": [
            {"hostname": hostname, "service": f"http://127.0.0.1:{port}"},
            {"service": "http_status:404"},
        ],
    }
    # JSON is a valid YAML subset. Keep the generated port out of shared config.
    with tempfile.TemporaryDirectory(dir=home) as tmp:
        path = Path(tmp) / "ingress.yml"
        path.write_text(json.dumps(config))
        path.replace(home / "ingress.yml")
        if url != "https://" + hostname:
            login = Path(tmp) / "peer-access.txt"
            login.touch(mode=0o600)
            login.write_text(f"https://{hostname}\npeer\n{password}\n")
            login.replace(access)
    return hostname, password


def launch(home, peer, handler, stop):
    with peer.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        host, password = prepare(home, server.server_port)
        server.RequestHandlerClass = peer.gateway_handler(handler, host, password)
        command = [
            "cloudflared",
            "tunnel",
            "--no-autoupdate",
            "--config",
            str(home / "ingress.yml"),
        ]
        subprocess.run(command + ["ingress", "validate"], check=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            while not stop.is_set() and peer.ACCESS.is_file():
                with subprocess.Popen(command + ["run"]) as child:
                    try:
                        while child.poll() is None and peer.ACCESS.is_file():
                            if stop.wait(1):
                                return
                    finally:
                        if child.poll() is None:
                            child.terminate()
                            try:
                                child.wait(timeout=6)
                            except subprocess.TimeoutExpired:
                                child.kill()
                stop.wait(5)
        finally:
            server.shutdown()
