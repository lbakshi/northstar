"""Loopback Skydive portal with optional SSH controller."""

import sys
import threading
import base64
import json
import math
import mimetypes
import os
import re
import subprocess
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
    "/practice.js": HERE / "practice.js",
    "/perception.js": HERE / "perception.js",
    "/three.module.js": THREE / "build/three.module.js",
    "/three.core.js": THREE / "build/three.core.js",
    "/orbit.js": THREE / "examples/jsm/controls/OrbitControls.js",
    "/loader.js": THREE / "examples/jsm/loaders/STLLoader.js",
}
PREVIEW_BUSY = threading.BoundedSemaphore(1)
PREVIEW_PYTHON = ROOT / "sim/so101/Saved/venv/bin/python"
SCENE = None
SCENE_LOCK = threading.Lock()
SCENE_MAX_BYTES = 1024 * 1024
SCENE_MAX_AGE_MS = 120_000


def checked_scene(value, now_ms):
    """Accept only bounded, passive points in the nominal arm base frame."""
    fields = {"device_id", "frame", "capture_ms", "points"}
    if (type(value) is not dict or not fields <= value.keys()
            or value.keys() - fields - {"recognition", "patches", "objects"}):
        raise ValueError("Invalid scene fields")
    stamp = value["capture_ms"]
    if (value["device_id"] != PROFILE["arm_id"]
            or value["frame"] != "nominal_arm_base_mm"
            or type(stamp) is not int
            or not 0 <= now_ms - stamp <= SCENE_MAX_AGE_MS):
        raise ValueError("Invalid scene identity or capture time")
    points = value["points"]
    if type(points) is not list or len(points) > 4096:
        raise ValueError("Invalid scene points")
    for point in points:
        if type(point) is not list or len(point) != 7:
            raise ValueError("Invalid scene point")
        if any(type(v) not in (int, float) or abs(v) > 3000 or not math.isfinite(v)
               for v in point[:3]):
            raise ValueError("Invalid scene coordinates")
        if any(type(v) is not int or not 0 <= v <= 255 for v in point[3:6]):
            raise ValueError("Invalid scene color")
        if type(point[6]) is not int or not 0 <= point[6] <= stamp:
            raise ValueError("Invalid scene observation time")
    # Relationships can only connect points from the same matched pair.
    def supported(indices, low, high):
        return (type(indices) is list and low <= len(indices) <= high
                and all(type(i) is int and 0 <= i < len(points) for i in indices)
                and len(set(indices)) == len(indices)
                and len({points[i][6] for i in indices}) == 1)

    patches = value.get("patches", [])
    groups = value.get("objects", [])
    if (type(patches) is not list or len(patches) > 4096
            or any(not supported(face, 3, 3) for face in patches)
            or type(groups) is not list or len(groups) > 12
            or any(type(g) is not dict or set(g) != {"kind", "indices"}
                   or g["kind"] not in ("neutral", "dark", "mixed", "red", "green", "blue", "yellow")
                   or not supported(g["indices"], 4, 160) for g in groups)):
        raise ValueError("Invalid scene support")
    if "recognition" in value:
        recognition = value["recognition"]
        if (type(recognition) is not dict
                or set(recognition) != {"status", "environment", "confidence"}
                or type(recognition["status"]) is not str
                or recognition["status"] not in (
                    "recognized", "distinct", "inconclusive", "learning")
                or (recognition["environment"] is not None
                    and (type(recognition["environment"]) is not str
                         or re.fullmatch(r"[0-9a-f]{16}", recognition["environment"]) is None))
                or type(recognition["confidence"]) not in (int, float)
                or not 0 <= recognition["confidence"] <= 1
                or not math.isfinite(recognition["confidence"])):
            raise ValueError("Invalid scene recognition")
    return value


def reject_nonfinite(_):
    raise ValueError("Nonfinite number")


def tool_m():
    site = ElementTree.parse(MODEL / "arm.xml").find(".//site[@name='gripperframe']")
    if site is None:
        raise ValueError("Missing gripper frame")
    return [float(v) for v in site.get("pos").split()]


def practice_config():
    """Description for local, synthetic Practice only."""
    profile = json.loads((ROOT / "sim/so101/planning/bench-v1.json").read_text())
    lens = json.loads((ROOT / "adapters/vision/wrist-v1.json").read_text())
    return dict(profile, lens=lens, tool_m=tool_m())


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
        link = dict(body.attrib, parts=parts)
        if body.get("name") == "gripper":
            link["tool_m"] = tool_m()
        links.append(link)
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

    def local_practice(self):
        return (not self.remote and LINK is None and self.local_host()
                and not any(CONFIG.get(k) for k in ("pi", "peer", "physical")))

    def practice_preview(self):
        """Run one bounded, local-only simulation with no Pi command path."""
        if (
            not self.local_practice()
            or self.headers.get("Origin") != self.origin()
            or self.headers.get("Content-Type") != "application/json"
            or self.headers.get("X-Skydive") != "practice"
        ):
            return self.send_error(403)

        def reply(status, result):
            payload = json.dumps(result, allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 1024:
                raise ValueError("Preview request too large")
            message = json.loads(self.rfile.read(size))
            if not isinstance(message, dict) or set(message) not in (
                {"scene"}, {"scene", "goal_counts"}
            ):
                raise ValueError("Expected a scene and optional goal counts")
            profile = practice_config()
            name = message["scene"]
            scenes = profile["scenes"]
            if type(name) is not str or name not in (*scenes, *profile["wrist"]["layouts_xy_mm"]):
                raise ValueError("Unknown practice scene")
            if "goal_counts" in message and (
                name not in scenes
                or type(message["goal_counts"]) is not list
                or len(message["goal_counts"]) != 6
                or any(type(v) is not int or not 0 <= v < PROFILE["counts_per_turn"]
                       for v in message["goal_counts"])
            ):
                raise ValueError("Expected six saved joint counts for a known scene")
        except (KeyError, TypeError, ValueError) as error:
            return reply(400, {"error": str(error)})
        if not PREVIEW_PYTHON.is_file():
            return reply(503, {"error": "Run ./sim/so101/practice setup in this checkout."})
        if not PREVIEW_BUSY.acquire(blocking=False):
            return reply(429, {"error": "A practice preview is already running."})
        try:
            run = subprocess.run(
                [str(PREVIEW_PYTHON), "-B", "-m", "sim.so101.planning.skydive"],
                input=json.dumps(message), text=True, capture_output=True,
                cwd=ROOT, timeout=30, check=False,
            )
            if run.returncode == 2:
                try:
                    error = json.loads(run.stdout)["error"]
                except (KeyError, TypeError, ValueError):
                    error = "Invalid practice request"
                if type(error) is not str or len(error) > 200:
                    error = "Invalid practice request"
                return reply(400, {"error": error})
            if run.returncode != 0:
                raise ValueError("Simulation failed")
            result = json.loads(run.stdout)
            if (
                not isinstance(result, dict)
                or result.get("simulation") is not True
                or result.get("motion_permitted") is not False
                or result.get("scene") != name
                or result.get("arm_id") != profile["arm_id"]
            ):
                raise ValueError("Invalid simulation result")
            return reply(200, result)
        except (OSError, subprocess.TimeoutExpired, ValueError):
            return reply(503, {"error": "Practice simulation unavailable."})
        finally:
            PREVIEW_BUSY.release()

    def do_POST(self):
        if self.path == "/practice/preview":
            try:
                return self.practice_preview()
            except (BrokenPipeError, ConnectionResetError):
                # The user left Practice or replaced a pending preview.
                return
        if self.path == "/astra/scene":
            if (not LINK or not self.remote or not self.local_host()
                    or self.headers.get("Origin") != self.origin()
                    or self.headers.get("X-Skydive") != "scene"
                    or self.headers.get("Content-Type") != "application/json"
                    or not getattr(self, "basic_authenticated", lambda: False)()):
                return self.send_error(403)
            try:
                size = int(self.headers["Content-Length"])
                if not 0 < size <= SCENE_MAX_BYTES:
                    raise ValueError("Bad scene size")
                message = json.loads(
                    self.rfile.read(size), parse_constant=reject_nonfinite,
                )
                scene = checked_scene(message, int(time.time() * 1000))
            except (KeyError, TypeError, ValueError, UnicodeDecodeError, RecursionError):
                return self.send_error(400)
            global SCENE
            with SCENE_LOCK:
                older = SCENE is not None and (
                    scene["capture_ms"] < SCENE["capture_ms"]
                    or (scene["capture_ms"] == SCENE["capture_ms"]
                        and not SCENE["points"] and bool(scene["points"]))
                )
                if not older:
                    SCENE = scene
            if older:
                return self.send_error(409)
            self.send_response(204)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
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
        elif self.path == "/astra/scene" and LINK:
            with SCENE_LOCK:
                payload = json.dumps(SCENE, allow_nan=False).encode()
            mime = "application/json"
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
            data = dict(CONFIG, frames=[], peer=True)
            if LINK:
                data["scene_v1"] = True
            payload = json.dumps(data).encode()
            mime = "application/json"
        elif self.path in ("/config", "/live"):
            if self.path == "/config" and self.local_practice():
                data = dict(CONFIG, practice=practice_config())
            elif self.path == "/live" and CONFIG.get("practice_only"):
                data = None
            else:
                data = CONFIG if self.path == "/config" else live()
                if self.path == "/config" and LINK:
                    data = dict(data, scene_v1=True)
            payload = json.dumps(data).encode()
            mime = "application/json"
        elif self.path in ("/practice.js", "/perception.js") and not self.local_practice():
            return self.send_error(404)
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
    practice_only = "--practice" in sys.argv
    if practice_only and sys.argv[1:] != ["--practice"]:
        raise SystemExit("Use --practice alone for the isolated simulator.")
    if "--pi" not in sys.argv:
        # The local workspace comparison imports the simulator on demand.
        sys.path.insert(0, str(ROOT))
    scout = json.loads((HERE.parent / "hardware/whoosh-v2.json").read_text())
    CONFIG = dict(
        profile=PROFILE,
        links=geometry(),
        frames=[] if practice_only else list(replay()),
        practice_only=practice_only,
        scout={k: scout[k] for k in ("vehicle_id", "craft_name", "board", "revision")},
    )
    server = ThreadingHTTPServer(("127.0.0.1", 8767 if practice_only else 8765), Handler)
    if "--pi" in sys.argv:
        LINK = bridge.Bridge("--pilot" in sys.argv, valid, PROFILE["arm_id"])
        CONFIG.update(pi=True, physical=LINK.enabled, streaming=True)
        threading.Thread(target=LINK.run, daemon=True).start()
    if "--peer" in sys.argv:
        if not LINK:
            raise SystemExit("Peer mode requires --pi")
        import peer

        threading.Thread(target=peer.launch, args=(Handler,), daemon=True).start()
    print(f"Skydive at http://127.0.0.1:{server.server_port}", flush=True)
    server.serve_forever()
