"""Local read-only Skydive bridge. No serial access or motion routes."""
import base64
import json
import mimetypes
import os
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODEL = ROOT / "sim/skyarm/upstream"
PROFILE = json.loads((ROOT / "sim/so101/twin/bench-v1.json").read_text())
HISTORY = HERE.parent / "hardware/Saved/cutlery/history/cutlery"
LIVE = Path(os.environ.get("SKYDIVE_SAMPLE", HERE / "Saved/sample.json"))
THREE = HERE / "node_modules/three"
FILES = {"/": HERE / "index.html", "/app.js": HERE / "app.js",
         "/three.module.js": THREE / "build/three.module.js",
         "/three.core.js": THREE / "build/three.core.js",
         "/orbit.js": THREE / "examples/jsm/controls/OrbitControls.js",
         "/loader.js": THREE / "examples/jsm/loaders/STLLoader.js"}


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
    return (isinstance(row, list) and len(row) == 5 and
            all(isinstance(v, list) and len(v) == 6 and
                all(type(x) is int and 0 <= x <= ceiling for x in v)
                for v, ceiling in zip(row, [4095, 4095, 2047, 255, 65535])) and
            all(j["range_min"] <= x <= j["range_max"]
                for j, x in zip(PROFILE["saved"].values(), row[0])))


def replay():
    path = HISTORY / "events.jsonl"
    if path.exists():
        with path.open() as stream:
            for line in stream:
                if '"photo"' not in line:
                    continue
                stamp, kind, file, row = json.loads(line)
                if kind == "photo" and re.fullmatch(r"cutlery/\d+\.jpg", file) and valid(row):
                    image = HISTORY / Path(file).name
                    if image.is_file():
                        FILES["/" + file] = image
                        yield dict(ms=stamp // 1000000, image="/" + file, row=row)


def live():
    try:
        data = json.loads(LIVE.read_bytes())
        now = time.time() * 1000
        ms, capture = data["ms"], data["capture_ms"]
        if (data["id"] == PROFILE["arm_id"] and valid(data["row"])
                and all(type(t) is int and 0 <= now-t < 2000 for t in (ms, capture))
                and abs(ms-capture) <= 250 and type(data["faults"]) is list
                and len(data["faults"]) == 6 and all(type(x) is bool for x in data["faults"])
                and base64.b64decode(data["jpeg"], validate=True).startswith(b"\xff\xd8")):
            return dict(ms=ms, capture=capture, image="data:image/jpeg;base64," + data["jpeg"],
                        row=data["row"], faults=data["faults"])
    except (OSError, KeyError, ValueError, TypeError):
        pass
    return None


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Host") not in ("localhost:8765", "127.0.0.1:8765"):
            return self.send_error(403)
        if self.path in ("/config", "/live"):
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
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if __name__ == "__main__":
    scout = json.loads((HERE.parent / "hardware/whoosh-v2.json").read_text())
    CONFIG = dict(profile=PROFILE, links=geometry(), frames=list(replay()),
                  scout={k: scout[k] for k in ("vehicle_id", "craft_name", "board", "revision")})
    print("Skydive at http://127.0.0.1:8765", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
