"""Local dual observer. No pilot, radio output, tunnel or second Pi connection."""
import http.client
import json
import struct
import termios
import threading

from adapters.hardware import whoosh
from adapters.skydive import server
from coordination.astra.whoosh import observe

PROFILE = json.loads((server.HERE.parent / "hardware/whoosh-v2.json").read_text())
BUS = threading.Lock()


def air65():
    if not BUS.acquire(blocking=False):
        return {"error": "USB busy"}
    try:
        with whoosh.connect(PROFILE["port"], PROFILE) as sample:
            return observe(PROFILE, sample, "usb")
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
                return dict(data, pilot=False)
    except (OSError, ValueError, http.client.HTTPException):
        pass
    finally:
        connection.close()
    return "Arm portal unavailable" if path == "/link" else None


class Observer(server.Handler):
    def do_POST(self):
        self.send_error(405)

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
    server.CONFIG = dict(profile=server.PROFILE, links=server.geometry(), frames=[],
                         pi=True, physical=False, streaming=False, air65=True,
                         scout={k: PROFILE[k] for k in ("vehicle_id", "craft_name", "board", "revision")})
    with server.ThreadingHTTPServer(("127.0.0.1", 8768), Observer) as observer:
        observer.serve_forever()
