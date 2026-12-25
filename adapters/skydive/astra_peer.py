"""Skydive's existing paired stream. Only supervised sessions may submit a move."""

import base64
from contextlib import ExitStack, contextmanager
from http.client import HTTPSConnection
from io import BytesIO
import json
import secrets
import threading
import time

from PIL import Image, ImageChops, ImageStat

from .bridge import scan_supported
from .server import PROFILE, SCENE_MAX_BYTES, checked_scene, valid

HOST = "skydive.northstar-bench.workers.dev"
ORIGIN = "https://" + HOST
ARM = PROFILE["arm_id"]


class ControllerNotReady(ValueError):
    """A device fault or missing hold prevents starting another physical task."""


class ViewChanged(ValueError):
    """The image changed while the arm and its targets remained stable."""


def _fresh(sample, now):
    """Only expired delivery is skippable. Invalid pairs and hazards always fail."""
    if (sample.get("id") != ARM or sample.get("pilot") is not True
            or sample.get("pilot_socket") is not True or not valid(sample.get("row"))
            or sample.get("torque") != [1] * 6 or sample.get("faults") != [False] * 6
            or not sample.get("generation") or sample.get("state") not in ("Holding", "Moving", "Settling")
            or sample.get("dragging") is not None):
        raise ControllerNotReady("Wrong device, missing drive feedback, stop or fault")
    if (not all(type(sample.get(k)) is int and sample[k] <= now
                for k in ("capture", "ms")) or abs(sample["capture"] - sample["ms"]) > 25):
        raise ValueError("Stale or unpaired wrist observation")
    if any(t < 5 or t >= 60 for t in sample["row"][3]):
        raise ControllerNotReady("Temperature needs review")
    return now - min(sample["capture"], sample["ms"]) < 350


def validate(sample, now):
    if not _fresh(sample, now):
        raise ValueError("Stale or unpaired wrist observation")


def thumbnail(jpeg):
    with Image.open(BytesIO(jpeg)) as image:
        if image.format != "JPEG" or image.size != (800, 600):
            raise ValueError("Unexpected wrist image")
        return image.convert("RGB").resize((80, 60))


def same_scene(before, current):
    """Veto changed observations. Similar thumbnails never prove clearance."""
    if (before["generation"] != current["generation"] or before["row"][1] != current["row"][1]
            or before["bounds"] != current["bounds"]
            or any(abs(a-b) > 2 for a, b in zip(before["row"][0], current["row"][0]))):
        raise ValueError("Arm changed during planning")
    difference = ImageChops.difference(thumbnail(before["jpeg"]), thumbnail(current["jpeg"]))
    if max(ImageStat.Stat(difference).mean) > 5 or difference.convert("L").getextrema()[1] > 60:
        raise ViewChanged("View changed during planning")


class Stream:
    """Consume images separately from the model. No reconnection or motion replay."""

    def __init__(self, socket, stop, *, permitted=False, slow_scan=False, observer=None):
        self.socket, self.stop, self.permitted = socket, stop, permitted
        self.feeds = (socket,) if observer is None else (socket, observer)
        self.slow_scan = slow_scan
        self.window = secrets.token_hex(16)
        self.condition = threading.Condition()
        self.latest = self.error = None
        self.receipts = {}
        self.sequence = 0
        self.events = None
        self.armed = False
        self.closed = threading.Event()
        self.departure = None

    def __enter__(self):
        self.readers = [threading.Thread(target=self._receive, args=(feed,), daemon=True)
                        for feed in self.feeds]
        for reader in self.readers:
            reader.start()
        return self

    def __exit__(self, *exc):
        self.closed.set()
        for feed in self.feeds:
            feed.close()
        for reader in self.readers:
            reader.join(timeout=2)

    def _receive(self, feed):
        last_capture = -1
        try:
            while not self.closed.is_set():
                message = feed.recv(timeout=2)
                if isinstance(message, str):
                    if feed is not self.socket:
                        raise ValueError("Unexpected command receipt on camera observer")
                    receipt = json.loads(message)
                    with self.condition:
                        if receipt.get("ok") is not True or receipt["seq"] not in self.receipts:
                            raise ValueError("Skydive command refused or not paired")
                        self.receipts[receipt["seq"]] = True
                        self.condition.notify_all()
                    continue
                header, jpeg = message.split(b"\n", 1)
                s = json.loads(header)
                if type(s["capture"]) is not int or s["capture"] <= last_capture:
                    raise ValueError("Out-of-order wrist frame")
                last_capture = s["capture"]
                feed.send(str(last_capture))
                if not jpeg.startswith(b"\xff\xd8") or not jpeg.endswith(b"\xff\xd9"):
                    raise ValueError("Incomplete camera frame")
                s["jpeg"] = jpeg
                with self.condition:
                    # Two viewers of the same Pi can receive the same exposure
                    # at different times. Never roll back a pose or let a late
                    # packet hide a stop, fault, event or pairing error.
                    if self.armed and self.events != s.get("events"):
                        raise ValueError("Controller intervention during task")
                    if (self.armed or self.permitted) and not _fresh(s, time.time() * 1000):
                        if self.slow_scan:
                            raise ValueError("Stale or unpaired wrist observation")
                        continue
                    if self.latest and last_capture <= self.latest["capture"]:
                        if last_capture == self.latest["capture"] and s != self.latest:
                            raise ValueError("Conflicting paired wrist observations")
                        continue
                    self.latest = s
                    self.condition.notify_all()
        except Exception as exc:
            with self.condition:
                self.error = exc
                self.condition.notify_all()

    def frame(self, *, after=-1, timeout=2):
        def available():
            if self.error:
                return True
            s = self.latest
            if s is None or s["capture"] <= after:
                return False
            # A stationary, armed reader may be between deliveries. Wait
            # within the caller's original deadline for a usable pair.
            return not self.armed or _fresh(s, time.time() * 1000)

        with self.condition:
            if not self.condition.wait_for(available, timeout):
                raise TimeoutError(f"No fresh wrist frame within {timeout*1000:.0f} ms")
            if self.error:
                raise RuntimeError("Interrupted Skydive stream") from self.error
            validate(self.latest, time.time() * 1000)
            return self.latest

    def observe(self):
        with self.condition:
            s = self.frame()
            if s["state"] != "Holding" or s.get("busy") != [] or not isinstance(s.get("events"), list):
                raise ControllerNotReady("Need verified idle hold and event feedback")
            if self.slow_scan and (not scan_supported(s.get("slow_scan")) or s["slow_scan"]["active"]):
                raise ValueError("Slow scan unavailable on this controller")
            if not self.armed:
                self.events = s["events"]
                self.armed = True
            return s

    def _send(self, sample, action, **payload):
        self.sequence += 1
        message = dict(action=action, capture=sample["capture"], generation=sample["generation"],
                       window=self.window, seq=self.sequence, **payload)
        with self.condition:
            self.receipts[self.sequence] = False
        self.socket.send(json.dumps(message))
        return self.sequence

    def _confirmed(self, held, cancelled, deadline):
        # The observer can beat the pilot's receipt. Recheck a newer exposure
        # in the main loop, or pair this one with the receipt while still fresh.
        end = min(deadline, time.monotonic() + .35)
        with self.condition:
            while self.latest is held:
                if self.error:
                    raise RuntimeError("Interrupted Skydive stream") from self.error
                if cancelled():
                    raise InterruptedError("Cancelled before confirming hold")
                remaining = end - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Missing Skydive command receipt")
                if all(self.receipts.values()):
                    validate(held, time.time() * 1000)
                    self.receipts.clear()
                    return True
                self.condition.wait(min(.025, remaining))
        return False

    def move(self, before, delta, cancelled, *, verify_path=None):
        if not self.permitted or not self.armed:
            raise PermissionError("No supervised motion grant")
        current = self.observe()
        same_scene(before, current)
        limit = 64 if self.slow_scan else 24
        if (len(delta) != 6 or not any(delta) or len(current["bounds"]) != 6 or
                any(type(d) is not int or abs(d) > limit or not low <= d <= high
                    for d, (low, high) in zip(delta, current["bounds"]))):
            raise ValueError("Invalid or out-of-bounds request")
        expected = [g+d for g,d in zip(current["row"][1], delta)]
        if verify_path is not None:
            # Screen the actual measured start used by this packet, including
            # any small drift since the planner's exposure. No command on veto.
            verify_path(current, delta)
        if self.slow_scan:
            # The model and collision screen use goal offsets. The Pi scan
            # accepts only a measured-origin pan with the same final target.
            pan = expected[0] - current["row"][0][0]
            lo, hi = current["bounds"][0]
            if (self.departure is not None or any(delta[1:]) or not lo <= pan <= hi
                    or abs(pan) > limit or pan * delta[0] <= 0):
                raise ValueError("Slow scan permits one bounded pan only")
            delta = [pan, 0, 0, 0, 0, 0]
        if cancelled():
            raise InterruptedError("Cancelled before send")
        validate(current, time.time() * 1000)
        try:
            self.departure = current
            self._send(current, "scan" if self.slow_scan else "move",
                       pose=current["row"][0], goals=current["row"][1], delta=delta)
            deadline = time.monotonic() + 8
            last_watch = current["capture"]
            stamp = current["capture"]
            while time.monotonic() < deadline:
                if cancelled():
                    raise InterruptedError("Cancelled during travel")
                s = self.frame(after=stamp, timeout=.35)
                stamp = s["capture"]
                if self.slow_scan and (
                    not scan_supported(s.get("slow_scan"))
                    or s["slow_scan"]["active"] != (s["state"] != "Holding")
                    or s["row"][1][1:] != expected[1:]
                    or any(abs(a-b) > 2 for a,b in zip(s["row"][0][1:], current["row"][0][1:]))
                ):
                    raise ValueError("Unexpected scan feedback")
                if s["state"] == "Holding" and s["generation"] != current["generation"]:
                    if (s["row"][1] != expected or s["busy"] or
                            not s["result"].startswith("Settled") or
                            self.slow_scan and abs(s["row"][0][0]-expected[0]) > 2 or
                            any(abs(v-t) > 8 for v,t in zip(s["row"][0], expected))):
                        raise ValueError("Unexpected settled target")
                    if self._confirmed(s, cancelled, deadline):
                        return s
                elif (s["state"] == "Moving" or self.slow_scan and s["state"] == "Settling") and stamp - last_watch >= 120:
                    if cancelled():
                        raise InterruptedError("Cancelled before watch")
                    self._send(s, "watch")
                    last_watch = stamp
            raise TimeoutError("No confirmed settling")
        except BaseException:
            # A send might have succeeded even if the connection then failed.
            # Never resume, reconnect or resubmit. Stop uses independent HTTP.
            self.stop(self.window)
            raise


def peer_headers(password):
    return {"Authorization": "Basic " + base64.b64encode(
        ("peer:" + password).encode()).decode(), "Origin": ORIGIN}


def publish_scene(payload, headers):
    """Best-effort geometry relay; its result never changes pilot authority."""
    try:
        checked_scene(payload, int(time.time() * 1000))
        body = json.dumps(payload, allow_nan=False, separators=(",", ":")).encode()
        if len(body) > SCENE_MAX_BYTES:
            return False
        http = HTTPSConnection(HOST, timeout=1)
        try:
            http.request("POST", "/astra/scene", body, headers={
                **headers, "Content-Type": "application/json", "X-Skydive": "scene",
            })
            response = http.getresponse()
            return response.status == 204
        finally:
            http.close()
    except Exception:
        return False


@contextmanager
def connection(password, *, permitted=False, slow_scan=False):
    """Fixed HTTPS origin and no redirects. A session never starts or engages the Pi."""
    from websockets.sync.client import connect

    headers = peer_headers(password)

    def stop(window):
        http = HTTPSConnection(HOST, timeout=2)
        try:
            http.request("POST", "/pilot", b'{"action":"stop"}', headers={
                **headers, "Content-Type":"application/json", "X-Skydive":"pilot",
                "X-Pilot-Window":window})
            response = http.getresponse()
            if response.status != 200 or not response.read(128).startswith(b"Stop sent"):
                raise RuntimeError("Stop refused")
        except Exception as exc:
            raise RuntimeError("Stop unconfirmed. Use the independent bench stop now.") from exc
        finally:
            http.close()
        # The HTTP receipt only confirms forwarding. Check the controller itself.
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            check = HTTPSConnection(HOST, timeout=1)
            try:
                check.request("GET", "/live", headers=headers)
                response = check.getresponse()
                if response.status != 200:
                    break
                sample = json.loads(response.read(2_000_000))
                if (sample and sample.get("id") == ARM and sample.get("state") == "Stopped"
                        and sample.get("busy") == [] and not sample.get("generation")
                        and 0 <= time.time()*1000 - sample["ms"] < 350):
                    return
            except Exception:
                break
            finally:
                check.close()
            time.sleep(.1)
        raise RuntimeError("Stop sent, hold unconfirmed. Check the arm at the bench now.")

    with ExitStack() as stack:
        def open_feed():
            return stack.enter_context(connect("wss://" + HOST + "/stream", additional_headers=headers,
                                               compression=None, proxy=None, open_timeout=6, close_timeout=1))

        # The bridge indexes pairs by capture, across viewers. Only the first
        # connection owns commands and their receipts. Neither is reconnected.
        pilot = open_feed()
        observer = open_feed() if permitted and not slow_scan else None
        with Stream(pilot, stop, permitted=permitted, slow_scan=slow_scan,
                    observer=observer) as session:
            if permitted:
                session.publish_scene = lambda payload: publish_scene(payload, headers)
            yield session
