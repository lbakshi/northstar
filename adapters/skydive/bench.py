"""Loopback observer or explicit Swarm bench. Reuses the existing arm session."""
import http.client
import json
import struct
import sys
import time
import termios
import threading

from adapters.hardware import whoosh, ranger_bench
from adapters.skydive import server
from coordination.astra.whoosh import observe

PROFILE = json.loads((server.HERE.parent / "hardware/whoosh-v2.json").read_text())
BUS = threading.Lock()
CANCEL = threading.Event()
SWARM = False
recent = {}


def air65():
    if not BUS.acquire(blocking=False):
        return {"error": "USB busy"}
    try:
        with whoosh.connect(PROFILE["port"], PROFILE) as sample:
            result = observe(PROFILE, sample, "usb")
            if SWARM:
                now = time.monotonic()
                for key in list(recent):
                    if now - recent[key] > 2:
                        del recent[key]
                recent[result["observation_id"]] = now
            return result
    except BlockingIOError:
        return {"error": "USB busy"}
    except (OSError, ValueError, IndexError, struct.error, termios.error):
        return {"error": "No verified USB reading"}
    finally:
        BUS.release()


def arm_read(path):
    connection = http.client.HTTPConnection("127.0.0.1", 8765, timeout=.8)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        if response.status == 200:
            data = json.loads(response.read())
            if path == "/link" and isinstance(data, str):
                return data
            if path == "/live" and isinstance(data, dict):
                return data if SWARM else dict(data, pilot=False)
    except (OSError, ValueError, http.client.HTTPException):
        pass
    finally:
        connection.close()
    return "Arm portal unavailable" if path == "/link" else None


def radio(message):
    if not isinstance(message, dict) or message.get("vehicle_id") != PROFILE["vehicle_id"]:
        raise ValueError("Wrong vehicle")
    if message.get("action") == "cancel":
        CANCEL.set()
        return "Cancellation requested"
    if not BUS.acquire(blocking=False):
        raise ValueError("USB busy. Wait for the current check.")
    try:
        stamp = recent.pop(message.get("observation_id"), None)
        if stamp is None or time.monotonic() - stamp > 2 or message.get("confirmed") is not True:
            raise ValueError("Confirm a fresh disarmed check")
        recent.clear()
        CANCEL.clear()
        return ranger_bench.run(PROFILE, message["action"], CANCEL)
    finally:
        BUS.release()


class Observer(server.Handler):
    def do_POST(self):
        if not SWARM:
            return self.send_error(405)
        if (not self.local_host() or self.headers.get("Origin") != self.origin()
                or self.headers.get("Sec-Fetch-Site") != "same-origin"
                or self.headers.get("Content-Type") != "application/json"
                or self.path not in ("/pilot", "/radio")
                or self.headers.get("X-Skydive") != self.path[1:]):
            return self.send_error(403)
        try:
            n = int(self.headers.get("Content-Length", 0))
            if not 0 < n <= 1024:
                raise ValueError("Bad request length")
            raw = self.rfile.read(n)
            if self.path == "/pilot":
                # Preserve the window, freshness and ownership checks at the pilot.
                client = self.headers.get("X-Pilot-Window", "")
                if not client or len(client) > 64:
                    return self.send_error(403)
                upstream = http.client.HTTPConnection("127.0.0.1", 8765, timeout=.9)
                try:
                    upstream.request("POST", "/pilot", raw, {
                        "Origin": "http://127.0.0.1:8765", "Content-Type": "application/json",
                        "X-Skydive": "pilot", "X-Pilot-Window": client})
                    response = upstream.getresponse()
                    code, body = response.status, response.read()
                finally:
                    upstream.close()
            else:
                body = radio(json.loads(raw)).encode()
                code = 200
        except (ValueError, TypeError, KeyError) as error:
            code, body = 409, str(error).encode()
        except (OSError, http.client.HTTPException, struct.error, termios.error, IndexError):
            code, body = 503, b"Hardware unavailable. Check local state."
        self.send_response(code)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.local_host():
            return self.send_error(403)
        if self.path not in ("/air65", "/live", "/link"):
            return super().do_GET()
        if self.headers.get("Sec-Fetch-Site") != "same-origin":
            return self.send_error(403)
        data = air65() if self.path == "/air65" else arm_read(self.path)
        body = json.dumps(data, allow_nan=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    SWARM = sys.argv[1:] == ["--swarm"]
    server.CONFIG = dict(profile=server.PROFILE, links=server.geometry(), frames=[],
                         pi=True, physical=SWARM, streaming=False, air65=True, radioBench=SWARM,
                         scout={k: PROFILE[k] for k in ("vehicle_id", "craft_name", "board", "revision")})
    with server.ThreadingHTTPServer(("127.0.0.1", 8769 if SWARM else 8768), Observer) as observer:
        observer.serve_forever()
