"""One authoritative pilot lease for both transports. All times are monotonic seconds."""
import json
import secrets
import threading
import time

INVITE = 300
SESSION = 1800
HEARTBEAT = 10


class Ownership:
    def __init__(self, link, clock=time.monotonic):
        self.link = link
        self.dispatch = link.command
        self.now = clock
        self.lock = threading.Lock()
        self.last_action = float("-inf")
        self.reset()

    def reset(self):
        self.mode = "Observe"
        self.owner = self.invite = self.guest = None
        self.deadline = self.end = 0
        self.epoch = secrets.token_urlsafe(16)

    def settled(self):
        s = self.link.sample
        return bool(s and s.get("state") in ("Holding", "Stopped") and s.get("busy") == []
                    and s.get("dragging") is None and not (s.get("slow_scan") or {}).get("active")
                    and all(0 <= time.time()*1000-s[k] < 700 for k in ("capture", "ms"))
                    and abs(s["capture"]-s["ms"]) <= 25 and self.now()-self.last_action >= 1)

    def revoke(self):
        stop = self.mode in ("Manual", "Astra", "Remote") and not self.settled()
        self.reset()
        if stop:
            self.dispatch({"action": "stop"}, ("local", "handoff"))

    def expire(self):
        if self.mode != "Observe" and self.now() >= min(self.deadline, self.end):
            self.revoke()

    def monitor(self):
        while True:
            time.sleep(.25)
            try:
                with self.lock:
                    self.expire()
            except (OSError, ValueError) as exc:
                print("Pilot revoked, verify stop:", exc, flush=True)

    def access(self, role, session, data):
        with self.lock:
            self.expire()
            op = data.get("op")
            window = data.get("window", "")
            if not isinstance(window, str) or len(window) > 64:
                raise ValueError("Invalid window")
            now = self.now()
            secret = {}
            if op == "accept":
                token = data.get("token")
                if (role != "guest" or not self.invite or not isinstance(token, str)
                        or not token.isascii() or not secrets.compare_digest(token, self.invite)):
                    raise ValueError("Invite invalid, expired or already claimed")
                if not self.settled():
                    raise ValueError("Wait for fresh stationary feedback")
                self.reset()
                self.mode = "Remote"
                self.guest = secrets.token_urlsafe(32)
                secret["session"] = self.guest
                self.deadline, self.end = now + HEARTBEAT, now + SESSION
            elif op == "valid":
                return {"valid": bool(self.guest and session == self.guest)}
            elif op in ("Take over", "Release"):
                if role != "peer" or not window:
                    raise ValueError("Sign in to take control")
                if op == "Release":
                    if self.owner != (role, window) or data.get("lease") != self.epoch:
                        raise ValueError("Pilot ownership changed")
                    self.revoke()
                else:
                    if data.get("visible") is not True:
                        raise ValueError("Open the Live arm view to take control")
                    self.revoke()
                    if self.settled():
                        self.mode = "Manual"
                        self.owner = (role, window)
                        self.end, self.deadline = float("inf"), now + HEARTBEAT
                    else:
                        secret["notice"] = "Control released. Wait for fresh stationary feedback, then take over again."
            elif op in ("Manual", "Astra", "Invite", "Observe", "Take back"):
                if role != "admin" or not window:
                    raise ValueError("Use the local Mac console")
                if op in ("Observe", "Take back"):
                    self.revoke()
                    if op == "Take back" and self.settled():
                        op = "Manual"
                    else:
                        op = "Observe"
                if op != "Observe":
                    if not self.settled():
                        raise ValueError("Wait for fresh stationary feedback or choose Observe")
                    self.reset()
                    self.mode = op
                    if op == "Invite":
                        self.invite = secrets.token_urlsafe(32)
                        secret["token"] = self.invite
                        self.deadline = self.end = now + INVITE
                    else:
                        self.owner = ("admin", window) if op == "Manual" else None
                        self.end, self.deadline = float("inf"), now + HEARTBEAT
            elif op != "status":
                raise ValueError("Unknown pilot operation")
            if role == "guest" and op != "accept" and not (self.guest and session == self.guest):
                raise ValueError("Guest access ended")
            if self.mode in ("Astra", "Remote") and not self.owner and window:
                if (role, self.mode) in (("astra", "Astra"), ("guest", "Remote")):
                    self.owner = (role, window)
            mine = bool(window and self.owner == (role, window))
            if mine and data.get("visible") is True:
                self.deadline = now + HEARTBEAT
            return dict(mode=self.mode, mine=mine, admin=role=="admin", peer=role=="peer", guest=role=="guest",
                        remaining=max(0, int(self.end-now)) if self.mode in ("Remote","Invite") else None,
                        lease=self.epoch if mine else None, **secret)

    def command(self, msg, client=None, *, role="astra", session=None):
        with self.lock:
            self.expire()
            window = client[1] if client else ""
            if role == "guest" and not (session and session == self.guest):
                raise ValueError("Guest access ended")
            action = msg["action"]
            if action != "stop":
                if not window or self.owner != (role, window) or msg.get("lease") != self.epoch:
                    raise ValueError("Pilot ownership changed")
                if role == "guest" and action in ("resume", "match_hold", "engage"):
                    raise ValueError("Local operator required")
            clean = {k:v for k,v in msg.items() if k != "lease"}
            if action != "watch":
                self.last_action = self.now()
            return self.dispatch(clean, client)


def reply(handler, data, code=200, cookie=None):
    payload = json.dumps(data).encode()
    handler.send_response(code)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(payload)))
    if cookie:
        handler.send_header("Set-Cookie", "__Host-northstar-pilot="+cookie+
                            "; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age="+str(SESSION))
    handler.end_headers()
    handler.wfile.write(payload)


def access_post(handler, call):
    try:
        if (not handler.local_host() or handler.headers.get("Origin") != handler.origin()
                or handler.headers.get("Content-Type") != "application/json"
                or not 0 < int(handler.headers.get("Content-Length","0")) <= 1024):
            return handler.send_error(403)
        data = json.loads(handler.rfile.read(int(handler.headers["Content-Length"])))
        if not isinstance(data, dict):
            raise ValueError("Expected object")
        result = call(data)
        reply(handler, result, cookie=result.pop("session",None))
    except (ValueError, OSError, TypeError, KeyError) as exc:
        reply(handler, dict(error=str(exc)), 409)
