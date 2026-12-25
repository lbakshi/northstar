"""A loopback-only queue. No Skydive credentials, telemetry or pilot routes."""

from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import subprocess
import threading
import time


def card(item):
    # Changing a displayed request invalidates an outstanding confirmation.
    token = sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()[:16]
    return {"id": f"issue-{item['number']}-{token}", "goal": item["goal"]}


class Board:
    def __init__(self, github=None, progress=None):
        self.lock = threading.RLock()
        self.github, self.progress = github, progress
        self.session = secrets.token_hex(16)
        self.counter = 0
        self.updated = None
        self.action = ""
        self.active = None
        self.waiting = []
        if not github:
            self.edit({"op": "reset"})

    def refresh(self):
        with self.lock:
            if self.github:
                self.updated = None
                self.active, self.waiting = self.github.snapshots()
                self.action = "Claimed on GitHub · Check Skydive for motion" if self.active else "No claimed goal"
                self.updated = time.monotonic()

    def snapshot(self):
        with self.lock:
            if self.github and (self.updated is None or time.monotonic() - self.updated > 25):
                return {"online": False}
            action = self.action
            if self.progress and self.active:
                try:
                    data = json.loads(self.progress.read_text())
                    if data["id"] == self.active["id"] and 0 <= time.time() - data["time"] < 80:
                        action = data["text"]
                except (OSError, TypeError, KeyError, ValueError):
                    pass
            if len(self.waiting) > 8:
                action += f" · Showing first 8 of {len(self.waiting)} waiting"
            display = card if self.github else dict
            return dict(online=True, session=self.session, action=action, clearing=False, cancelling=False,
                        active=display(self.active) if self.active else None,
                        waiting=[display(item) for item in self.waiting[:8]])

    def request(self, message):
        with self.lock:
            snapshot = self.snapshot()
            if not snapshot["online"] or message.get("session") != self.session:
                raise RuntimeError("Expired view")
            ids = [item["id"] for item in snapshot["waiting"]]
            if message.get("op") == "clear" and ids and message.get("ids") == ids:
                selected = self.waiting[:8]
                self.waiting = self.waiting[8:]
            elif (message.get("op") == "cancel" and self.active
                  and message.get("id") == snapshot["active"]["id"]):
                selected = [self.active]
                self.active = None
                self.action = "Cancelled · Waiting tasks stay paused"
            else:
                raise RuntimeError("Review the refreshed queue")
            if self.github:
                self.updated = None
                for item in selected:
                    self.github.withdraw(item)
                self.refresh()
            return {"ok": True}

    def edit(self, message):
        if self.github:
            raise ValueError("Examples only")

        def add(goal):
            self.counter += 1
            self.waiting.append({"id": f"example-{self.counter}", "goal": goal})

        with self.lock:
            if message["op"] == "reset":
                self.waiting = []
                add("Inspect the tree from the gripper camera")
                add("Find a branch with room for the red ornament")
                add("Check whether the star is visible")
                self.active = self.waiting.pop(0)
                self.action = "Example · Comparing two views of the lower branches"
                return "Loaded one active example and two waiting goals."
            if message["op"] == "add":
                goal = message["goal"]
                if (not isinstance(goal, str) or not goal.strip() or len(goal) > 140
                        or not goal.isprintable() or len(self.waiting) >= 8):
                    raise ValueError()
                add(goal)
                return "Example added to the waiting list."
            if message["op"] == "advance":
                self.active = self.waiting.pop(0) if self.waiting else None
                self.action = "Example · Inspecting the wrist view" if self.active else "Examples finished"
                return "Next example selected." if self.active else "No waiting examples."
            raise ValueError()


def handler(board, port):
    body = Path(__file__).with_name("astra_desk.html").read_text().replace(
        "/*DEMO*/", json.dumps(board.github is None)).encode()
    host = f"127.0.0.1:{port}"

    class Desk(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, data, mime="application/json"):
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
                             "style-src 'unsafe-inline'; img-src data:; connect-src 'self'; "
                             "frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.headers.get("Host") != host:
                return self.send_error(403)
            if self.path == "/":
                return self.reply(body, "text/html; charset=utf-8")
            if self.path == "/astra/queue":
                return self.reply(json.dumps(board.snapshot()).encode())
            self.send_error(404)

        def do_POST(self):
            if (self.headers.get("Host") != host or self.headers.get("Origin") != "http://" + host
                    or self.headers.get("X-Skydive") != "astra"
                    or self.headers.get("Content-Type") != "application/json"):
                return self.send_error(403)
            try:
                count = int(self.headers["Content-Length"])
                if not 0 < count <= 2048:
                    raise ValueError()
                message = json.loads(self.rfile.read(count))
                if not isinstance(message, dict):
                    raise ValueError()
                if self.path == "/astra/queue":
                    result = board.request(message)
                elif not board.github and self.path == "/examples":
                    result = {"message": board.edit(message)}
                else:
                    return self.send_error(404)
                self.reply(json.dumps(result).encode())
            except (ValueError, KeyError, TypeError):
                self.send_error(400)
            except (RuntimeError, OSError, subprocess.SubprocessError):
                self.send_error(409)

    return Desk


def serve(board):
    port = 8779 if board.github else 8778

    def watch():
        while True:
            try:
                board.refresh()
            except (ValueError, KeyError, RuntimeError, OSError, subprocess.SubprocessError):
                print("GitHub unavailable or queue ambiguous. Check gh auth and labels.", flush=True)
            time.sleep(10)

    with ThreadingHTTPServer(("127.0.0.1", port), handler(board, port)) as http:
        if board.github:
            threading.Thread(target=watch, daemon=True).start()
        print(f"Local queue only · http://127.0.0.1:{http.server_port}/", flush=True)
        http.serve_forever()


if __name__ == "__main__":
    serve(Board())
