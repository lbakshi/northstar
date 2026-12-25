"""Loopback Skydive portal with optional SSH controller."""

import sys
import threading
import base64
import json
import mimetypes
import os
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from xml.etree import ElementTree

if __package__:
    from . import bridge
else:
    import bridge

LINK = None
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODEL = ROOT / "sim/skyarm/upstream"
PROFILE = json.loads((ROOT / "sim/so101/twin/bench-v1.json").read_text())
HISTORY = HERE.parent / "hardware/Saved/cutlery/history/cutlery"
LIVE = Path(os.environ.get("SKYDIVE_SAMPLE", HERE / "Saved/sample.json"))
THREE = HERE / "node_modules/three"
FILES = {
    "/": HERE / "index.html",
    "/app.js": HERE / "app.js",
    "/three.module.js": THREE / "build/three.module.js",
    "/three.core.js": THREE / "build/three.core.js",
    "/orbit.js": THREE / "examples/jsm/controls/OrbitControls.js",
    "/loader.js": THREE / "examples/jsm/loaders/STLLoader.js",
}


def geometry():
    body = ElementTree.parse(MODEL / "arm.xml").find(".//body[@name='base']")
    links = []
    for key in [None, *PROFILE["saved"]]:
        if key:
            body = body.find("body")
            joint = body.find("joint")
            if joint.get("name") != key or joint.get("axis").split() != ["0", "0", "1"]:
                raise ValueError("Unexpected joint frame")
        parts = [g.attrib for g in body.findall("geom[@class='visual']")]
        for part in parts:
            name = part["mesh"] + ".stl"
            FILES["/" + name] = MODEL / "assets" / name
        links.append(dict(body.attrib, parts=parts))
    return links


def valid(row):
    return (
        isinstance(row, list)
        and len(row) == 5
        and all(
            isinstance(v, list)
            and len(v) == 6
            and all(type(x) is int and 0 <= x <= ceiling for x in v)
            for v, ceiling in zip(row, [4095, 4095, 2047, 255, 65535])
        )
        and all(
            j["range_min"] <= x <= j["range_max"]
            for j, x in zip(PROFILE["saved"].values(), row[0])
        )
    )


def replay():
    path = HISTORY / "events.jsonl"
    if path.exists():
        with path.open() as stream:
            for line in stream:
                if '"photo"' not in line:
                    continue
                stamp, kind, file, row = json.loads(line)
                if (
                    kind == "photo"
                    and re.fullmatch(r"cutlery/\d+\.jpg", file)
                    and valid(row)
                ):
                    image = HISTORY / Path(file).name
                    if image.is_file():
                        FILES["/" + file] = image
                        yield dict(ms=stamp // 1000000, image="/" + file, row=row)


def live():
    try:
        data = json.loads(LIVE.read_bytes())
        now = time.time() * 1000
        ms, capture = data["ms"], data["capture_ms"]
        if (
            data["id"] == PROFILE["arm_id"]
            and valid(data["row"])
            and all(type(t) is int and 0 <= now - t < 2000 for t in (ms, capture))
            and abs(ms - capture) <= 250
            and type(data["faults"]) is list
            and len(data["faults"]) == 6
            and all(type(x) is bool for x in data["faults"])
            and base64.b64decode(data["jpeg"], validate=True).startswith(b"\xff\xd8")
        ):
            return dict(
                ms=ms,
                capture=capture,
                image="data:image/jpeg;base64," + data["jpeg"],
                row=data["row"],
                faults=data["faults"],
            )
    except (OSError, KeyError, ValueError, TypeError):
        pass
    return None


class Handler(BaseHTTPRequestHandler):
    remote = False

    def origin(self):
        return "http://" + self.headers["Host"]

    def stream_allowed(self):
        return not self.remote

    def local_host(self):
        return self.headers.get("Host") in (
            f"localhost:{self.server.server_port}",
            f"127.0.0.1:{self.server.server_port}",
        )

    def do_POST(self):
        if (
            not LINK
            or self.path != "/pilot"
            or not self.local_host()
            or self.headers.get("Origin") != self.origin()
            or self.headers.get("Content-Type") != "application/json"
            or self.headers.get("X-Skydive") != "pilot"
        ):
            return self.send_error(403)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 1024:
                raise ValueError("Bad request size")
            message = json.loads(self.rfile.read(size))
            if not isinstance(message, dict):
                raise ValueError("Invalid command")
            client = (
                "peer" if self.remote else "local",
                self.headers.get("X-Pilot-Window", ""),
            )
            result = LINK.command(message, client)
            status = 200
        except (ValueError, KeyError, TypeError, OSError) as exc:
            status, result = 409, str(exc)
        self.send_response(status)
        self.end_headers()
        self.wfile.write(result.encode())

    def log_message(self, *args):
        pass

    def do_GET(self):
        if not self.local_host():
            return self.send_error(403)
        if self.path == "/stream" and LINK:
            if __package__:
                from . import stream
            else:
                import stream
            return stream.serve(self, LINK)
        if self.path == "/workspace":
            if self.remote or LINK is not None or CONFIG.get("pi"):
                return self.send_error(404)
            from sim.workspace.active import comparison_html

            payload = comparison_html().encode("utf-8")
            mime = "text/html; charset=utf-8"
        elif LINK and self.path == "/live":
            sample = LINK.sample
            payload = json.dumps(
                sample if bridge.recent(sample, 2000) else None
            ).encode()
            mime = "application/json"
        elif self.path == "/link":
            payload = json.dumps(
                LINK.status if LINK else "No paired Pi session"
            ).encode()
            mime = "application/json"
        elif self.remote and self.path == "/config":
            payload = json.dumps(dict(CONFIG, frames=[], peer=True)).encode()
            mime = "application/json"
        elif self.path in ("/config", "/live"):
            payload = json.dumps(CONFIG if self.path == "/config" else live()).encode()
            mime = "application/json"
        elif self.path in FILES:
            file = FILES[self.path]
            payload = file.read_bytes()
            mime = mimetypes.guess_type(file)[0] or "application/octet-stream"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if __name__ == "__main__":
    if "--pi" not in sys.argv:
        # Local practice imports the observation-only simulation when requested.
        sys.path.insert(0, str(ROOT))
    scout = json.loads((HERE.parent / "hardware/whoosh-v2.json").read_text())
    CONFIG = dict(
        profile=PROFILE,
        links=geometry(),
        frames=list(replay()),
        scout={k: scout[k] for k in ("vehicle_id", "craft_name", "board", "revision")},
    )
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    if "--pi" in sys.argv:
        LINK = bridge.Bridge("--pilot" in sys.argv, valid, PROFILE["arm_id"])
        CONFIG.update(pi=True, physical=LINK.enabled, streaming=True)
        threading.Thread(target=LINK.run, daemon=True).start()
    if "--peer" in sys.argv:
        if not LINK:
            raise SystemExit("Peer mode requires --pi")
        import peer

        threading.Thread(target=peer.launch, args=(Handler,), daemon=True).start()
    print("Skydive at http://127.0.0.1:8765", flush=True)
    server.serve_forever()
