"""Socket adapter for the Rust cockpit. Shadow mode cannot acquire a lease or POST."""

import base64
import datetime
import http.client
import json
import os
from pathlib import Path
import select
import socket
import subprocess
import sys
import textwrap
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pilot import NAMES, Pilot, xyz, ray, triangulate, sweep

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from resident import publish  # noqa: E402


def stamp(t):
    return datetime.datetime.fromtimestamp(t / 1000, datetime.timezone.utc).strftime(
        "%H:%M:%S.%f"
    )[:-3]


class Cockpit:
    def __init__(self, live):
        self.live = live
        self.window = str(uuid.uuid4())
        self.mode = "Observe" if live else "Shadow"
        self.next_access = 0
        self.hot = [None] * 6
        self.last = 0
        self.p = Pilot(json.loads((ROOT / "site/config").read_text()), self.command)
        self.shown = None
        self.pins = []
        self.first = None
        self.photo = None
        self.estimate = ""
        self.buttons = {}
        self.renderer = subprocess.Popen(
            [HERE / "northstar-cockpit"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
        )

    def request(self, path, data=None):
        if not self.live and (path != "/live" or data is not None):
            raise PermissionError()
        conn = http.client.HTTPConnection("127.0.0.1", 18765, timeout=0.45)
        try:
            conn.request(
                "GET" if data is None else "POST",
                path,
                None if data is None else json.dumps(data),
                headers={
                    "Origin": "http://127.0.0.1:18765",
                    "Content-Type": "application/json",
                    "X-Skydive": "pilot",
                    "X-Pilot-Window": self.window,
                },
            )
            r = conn.getresponse()
            body = r.read().decode()
            if r.status != 200:
                raise ValueError(
                    body[:100] if path == "/pilot" else "Gateway unavailable"
                )
            return body if path == "/pilot" else json.loads(body)
        finally:
            conn.close()

    def command(self, msg):
        if msg["action"] != "stop":
            if not self.p.lease:
                raise PermissionError()
            msg = dict(msg, lease=self.p.lease)
        return self.request("/pilot", msg)

    def poll(self, force=False):
        p = self.p
        try:
            lease = p.lease
            if self.live and (force or time.monotonic() >= self.next_access):
                own = self.request(
                    "/ownership", dict(op="status", window=self.window, visible=True)
                )
                self.mode = own["mode"]
                lease = own["lease"] if own["mine"] and self.mode == "Astra" else None
                self.next_access = time.monotonic() + 1.5
            s = self.request("/live")
            p.update(s, lease)
            if s:
                now = s["ms"]
                if not 0 <= now - self.last <= 500:
                    self.hot = [None] * 6
                self.last = now
                self.hot = [
                    (a or now) if t > 70 else None
                    for t, a in zip(s["row"][3], self.hot)
                ]
        except Exception as e:
            if p.pending:
                p.stop("Lost live sequence feedback")
            p.update({}, None)
            self.next_access = 0
            print("Feed error", type(e).__name__, flush=True)

    def model(self):
        p = self.p
        s = p.s
        now = int(time.time() * 1000)
        paired = p.paired()
        state = s.get("state", "Offline")
        capture = s.get("capture", 0)
        ms = s.get("ms", 0)
        rows = p.rows
        preview = bool(p.preview and p.preview == p.key())
        start = p.page * 6
        path = []
        readings = []
        alarms = []
        lines = [
            "Northstar · Rust cockpit · 1200x820",
            "Pilot · " + self.mode + (" · You" if p.lease else " · View only"),
            "SO-101 follower · " + str(s.get("id", "offline")) + " · " + state,
            "Wrist camera",
            "Joint\tNow\tGoal\tΔ ct\tLoad\t°C\tCurrent",
        ]
        if s:
            pose, goals, raw, temp, current = s["row"]
            for i, name in enumerate(NAMES):
                load = raw[i] & 1023
                alarms.append(
                    bool(
                        s["faults"][i]
                        or load >= 120
                        or temp[i] < 5
                        or (self.hot[i] and ms - self.hot[i] >= 5000)
                    )
                )
                row = list(
                    map(
                        str,
                        [
                            name.replace("_", " "),
                            pose[i],
                            goals[i],
                            goals[i] - pose[i],
                            load,
                            temp[i],
                            current[i],
                            s["drive"][i],
                        ],
                    )
                )
                readings.append(row)
                lines.append("\t".join(row[:-1]))
            lines.append(
                f"Frame {stamp(capture)} · Pose {stamp(ms)} UTC · age {now - min(capture, ms)} ms · skew {abs(capture - ms)} ms"
            )
            lines.append(
                "Torque "
                + str(s["torque"])
                + " · Drive "
                + str(s["drive"])
                + " · Faults "
                + str(s["faults"])
            )
            lines.append("Travel bounds ct " + str(s.get("bounds")))
            lines.append(
                "Warnings " + str([NAMES[i] for i, a in enumerate(alarms) if a])
            )

            def location(n, counts):
                tool, eye = xyz(p.config, counts)
                return n + "  " + " / ".join(",".join(map(str, t)) for t in (tool, eye))

            path.append(location("Now", pose))
            lines.append("Tool XYZ / Arducam XYZ mm " + path[0])
            if preview:
                point = goals[:]
                for k, d in enumerate(rows):
                    point = [a + b for a, b in zip(point, d)]
                    loc = location(f"{k + 1:02}", point)
                    lines.append("Preview " + loc)
                    if start <= k < start + 6:
                        path.append(loc)
        stopped = state == "Stopped"
        resume = bool(p.lease and stopped and paired and s.get("faults") == [False] * 6)
        joint = s.get("hold_joint")
        match = bool(resume and s.get("hold_ticket") and joint in NAMES)
        label = (
            "Hold J" + str(NAMES.index(joint) + 1) + " here"
            if match
            else "No hold ticket"
        )
        if match:
            lines.append("Match hold at measured position: " + joint)
        if self.pins:
            lines.append("Provisional pins XYZ mm " + str(self.pins))
        if preview:
            lines.append(self.estimate)
        lines.append(
            "Click the same static feature in two different held views to pin XYZ. Approximate optics. "
            + ("First pin set." if self.first else "")
        )
        result = s.get("result") or "No feedback"
        events = s.get("events") or []
        if events:
            event = events[-1]
            lines.append(
                f"Latest event {event['id']} at {stamp(event['ms'])} UTC: {event['text']}"
            )
            if (
                state == "Holding"
                and result.startswith("Self-recovering")
                and event["tone"] == "ok"
            ):
                result = event["text"]
        if s:
            lines.append(f"Controller busy indices (zero based): {s.get('busy')}")
        lines += [
            "Unmapped gaps unknown. Check wrist and map before contact.",
            result,
            p.notice,
            "Sequence offsets in counts: " + str(rows),
        ]
        notes = textwrap.wrap(p.notice, 44)[:3] + textwrap.wrap(result, 44)[:3]
        data = dict(
            image=s.get("image", ""),
            owner=lines[1],
            canStop=self.live,
            state=state,
            fresh=paired,
            clear=p.clear(),
            age=f"{now - min(ms, capture)} ms" if s else "Missing",
            time=stamp(capture) + " UTC" if s else "",
            skew=f"{abs(ms - capture)} ms" if s else "-",
            sweep=f"{s.get('sweep_us', 0) / 1000:.1f} ms",
            torque="6 / 6 ON" if s.get("torque") == [1] * 6 else "Check",
            health="Fault"
            if not p.clear()
            else "Warning"
            if any(alarms)
            else "No faults",
            joints=readings,
            alarms=alarms,
            count=f"{len(rows)} moves   {p.page + 1}/{max(1, (len(rows) + 5) // 6)}",
            rows=[
                f"{i + 1:02} " + "".join(f"{n:6}" for n in row)
                for i, row in enumerate(rows)
                if start <= i < start + 6
            ],
            path=path[-6:],
            notes=notes,
            mapText=self.estimate
            if preview
            else f"Pins {len(self.pins)}   /   "
            + (
                "Click same point from new pose"
                if self.first
                else "Click image to pin a feature"
            ),
            resetPins=bool(self.pins or self.first),
            warning=not p.clear() or stopped or any(alarms),
            stopped=stopped,
            resume=resume,
            match=match,
            matchLabel=label,
            edit=bool(rows and not p.pending),
            prev=start > 0,
            next=start + 6 < len(rows),
            preview=bool(rows and p.ready()),
            send=bool(preview and p.ready()),
        )
        return data, lines

    def frame(self, interactive):
        data, lines = self.model()
        self.renderer.stdin.write(json.dumps(data).encode() + b"\n")
        self.renderer.stdin.flush()
        out = json.loads(self.renderer.stdout.readline())
        if not out["valid"]:
            lines.append("INVALID CAMERA FRAME. Motion disabled.")
        if not data["fresh"]:
            lines.append("Stale or missing feedback.")
        buttons = out["buttons"]
        if interactive:
            self.shown = self.p.key()
            self.photo = (
                self.p.s["row"][0][:]
                if out["valid"] and data["fresh"] and self.p.s["state"] == "Holding"
                else None
            )
            self.buttons = buttons
        lines.append(
            "Enabled click centers: "
            + ", ".join(
                f"{k} ({x + w // 2},{y + h // 2})"
                for k, (x, y, w, h) in buttons.items()
            )
        )
        return dict(image=out["image"], text="\n".join(lines))

    def interact(self, op):
        action = op.get("action")
        key = None
        if action == "click":
            x, y = op["x"], op["y"]
            key = next(
                (
                    k
                    for k, (a, b, w, h) in self.buttons.items()
                    if a <= x < a + w and b <= y < b + h
                ),
                None,
            )
        if key == "stop" and self.live:
            self.p.stop("Stop requested by pilot")
        self.poll(action != "observe")
        if action == "click" and key == "resetPins":
            self.pins.clear()
            self.first = None
            self.p.preview = None
            self.p.notice = "Pins cleared."
        elif (
            action == "click"
            and self.photo
            and 216 <= x < 734
            and 111 <= y < 499
            and not self.p.pending
        ):
            self.p.preview = None
            line = ray(self.p.config, self.photo, x, y)
            if not self.first:
                self.first = line
                self.p.notice = "First ray stored. No depth from one view."
            else:
                try:
                    point, gap = triangulate(self.first, line)
                    self.pins = (self.pins + [point])[-32:]
                    self.first = None
                    self.p.notice = f"Approx XYZ {point} mm. Ray gap {gap} mm."
                except ValueError as e:
                    self.p.notice = str(e)
        elif action == "draft":
            self.p.draft(op["rows"])
        elif action == "click" and key != "stop":
            try:
                self.p.click(key, self.shown)
                if key == "preview" and self.p.preview:
                    self.estimate = sweep(
                        self.p.config, *self.p.s["row"][:2], self.p.rows, self.pins
                    )
            except (OSError, ValueError, http.client.HTTPException):
                self.p.reset("Control refused or unconfirmed. Reobserve.")
        # A command round trip may already span several telemetry samples.
        if self.p.pending:
            self.poll()
        return self.frame(True)


def serve(live):
    os.umask(0o077)
    path = ROOT / ("view.sock" if live else "shadow.sock")
    path.unlink(missing_ok=True)
    c = Cockpit(live)
    with socket.socket(socket.AF_UNIX) as server, ThreadPoolExecutor(1) as pool:
        server.bind(str(path))
        server.listen(3)
        upload = None
        next_frame = 0
        while True:
            started = time.monotonic()
            c.poll()
            # Avoid an extra spectator render while supervising a physical row.
            if not c.p.pending and time.monotonic() >= next_frame and (not upload or upload.done()):
                stamp_ms = int(time.time() * 1000)
                data = base64.b64decode(c.frame(False)["image"])
                if live:
                    upload = pool.submit(publish, data, stamp_ms)
                next_frame = time.monotonic() + 2
            # Include the request time in the pending poll period.
            wait = max(0, started + 0.04 - time.monotonic()) if c.p.pending else 0.22
            if not select.select([server], [], [], wait)[0]:
                continue
            client, _ = server.accept()
            with client:
                client.settimeout(0.35)
                try:
                    op = json.loads(client.recv(8192))
                    result = c.interact(op)
                    client.sendall(json.dumps(result).encode())
                except (
                    socket.timeout,
                    ConnectionError,
                    json.JSONDecodeError,
                    KeyError,
                    TypeError,
                ) as e:
                    if c.p.pending:
                        c.p.stop("Control connection interrupted")
                    print("Socket request failed", type(e).__name__, flush=True)
                    if c.renderer.poll() is not None:
                        raise


if __name__ == "__main__":
    if sys.argv[1:] not in (["--live"], ["--shadow"]):
        raise SystemExit("Specify --shadow or --live")
    serve(sys.argv[1] == "--live")
