"""In-memory, loopback-only camera/map comparison. No command or capture path."""
import base64
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Condition
import time

import cv2 as cv

from coordination.astra.visual_map import VisualMap
from .feed import read_skydive, whoosh


HERE = Path(__file__).resolve().parent
TEMPLATE = (HERE/"viewer.html").read_text()
MAX_AGE_MS = 2000


def fresh(ms):
    return 0 <= time.time_ns()//1_000_000 - ms < MAX_AGE_MS


def paired(world, frame):
    state = world.observe(frame)
    state["image"] = "data:image/jpeg;base64," + base64.b64encode(frame.jpeg).decode("ascii")
    return state


class Observer:
    """Decouple publishers from matching. Keep one pending frame per source."""
    def __init__(self):
        self.lock = Condition()
        self.pending = {}
        self.received = {}
        self.latest = None
        self.world = VisualMap()

    def offer(self, frame):
        if frame is None or frame.time_source == "synthetic" or not fresh(frame.at_ms):
            return
        key = frame.camera.vehicle_id, frame.camera.camera_id
        with self.lock:
            if frame.at_ms <= self.received.get(key, -1):
                return
            self.received[key] = frame.at_ms
            self.pending[key] = frame
            self.lock.notify()

    def process(self):
        with self.lock:
            self.lock.wait_for(lambda: self.pending)
            key = min(self.pending, key=lambda k: self.pending[k].at_ms)
            frame = self.pending.pop(key)
        if not fresh(frame.at_ms) or frame.at_ms < self.world.latest:
            return
        try:
            result = paired(self.world, frame)
        except (cv.error, ValueError):
            self.latest = None
            return
        self.latest = result if fresh(frame.at_ms) else None

    def run(self):
        while True:
            self.process()

    def snapshot(self):
        latest = self.latest
        if latest and fresh(latest["at_ms"]):
            return latest
        return None


def from_skydive(observer, camera):
    while True:
        try:
            observer.offer(read_skydive(camera))
        except (HTTPException, OSError, ValueError, TypeError, KeyError, AttributeError):
            # Drop missing pairs. Nothing refreshes the display except another valid image.
            pass
        time.sleep(.15)


def from_scout(observer, camera, stream):
    for line in stream:
        try:
            observer.offer(whoosh(camera, json.loads(line)))
        except (ValueError, TypeError, KeyError):
            continue


def server(observer, port=8766):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            port = self.server.server_port
            if self.headers.get("Host") not in (f"localhost:{port}", f"127.0.0.1:{port}"):
                return self.send_error(403)
            if self.path == "/":
                body, content = TEMPLATE, "text/html; charset=utf-8"
            elif self.path == "/frame":
                body = json.dumps(observer.snapshot(), allow_nan=False, separators=(",", ":"))
                content = "application/json"
            else:
                return self.send_error(404)
            data = body.encode()
            self.send_response(200)
            self.send_header("Content-Type", content)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(data)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
