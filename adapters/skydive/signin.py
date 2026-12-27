"""Browser-only peer sign-in. Session secrets live in memory for one tunnel."""

from http.cookies import SimpleCookie, CookieError
import hmac
import secrets
import threading
import time
from urllib.parse import parse_qs

COOKIE = "__Host-skydive"
WEEK = 7 * 24 * 60 * 60
PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Northstar · Peer access</title>
<style>
body{margin:0;background:#f4f5f2;color:#173c33;display:grid;min-height:100dvh;
place-items:center;font:16px system-ui}main{width:min(340px,80vw)}
h1{font-size:38px;letter-spacing:-1.5px;margin:6px 0 24px}small{letter-spacing:2px}
label{display:block;margin:18px 0}input:not([type=checkbox]),button{display:block;
box-sizing:border-box;width:100%;padding:12px;margin-top:6px;border:1px solid #aabbb6;
border-radius:6px;font:inherit}button{background:#173c33;color:white;cursor:pointer}
p{font-size:14px;color:#546961}strong{color:#963a32}</style>
<main><small>ASTRA / PEER ACCESS</small><h1>Northstar</h1>"""
LOGIN = """<form method="post" action="/login">
<label>Username<input name="username" autocomplete="username" value="peer" required></label>
<label>Password<input name="password" autocomplete="current-password" type="password" required></label>
<label><input type="checkbox" name="remember"> Remember this browser for 7 days</label>
<p>Only on a trusted device. Anyone using this browser profile can pilot the arm.
Access ends if the tunnel restarts.</p><button>Sign in</button></form></main></html>"""
LOGOUT = """<form method="post" action="/logout">
<button name="action" value="forget">Forget this browser and sign out</button></form></main></html>"""


class Sessions:
    def __init__(self, password):
        self.password = password.encode()
        self.expiry = {}
        self.lock = threading.Lock()

    @staticmethod
    def token(req):
        cookies = SimpleCookie()
        try:
            cookies.load(req.headers.get("Cookie", ""))
        except CookieError:
            return ""
        return cookies[COOKIE].value if COOKIE in cookies else ""

    def valid(self, req):
        with self.lock:
            return self.expiry.get(self.token(req), 0) > time.monotonic()

    @staticmethod
    def page(req, content, code=200):
        body = (PAGE + content).encode()
        req.send_response(code)
        req.send_header("Content-Type", "text/html; charset=utf-8")
        req.send_header("Content-Length", str(len(body)))
        req.send_header("Cache-Control", "no-store")
        req.send_header("Referrer-Policy", "same-origin")
        req.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
        )
        req.end_headers()
        req.wfile.write(body)

    def submit(self, req):
        if (
            req.headers.get("Origin") != req.origin()
            or req.headers.get_content_type() != "application/x-www-form-urlencoded"
        ):
            return req.send_error(403)
        try:
            size = int(req.headers.get("Content-Length", "0"))
            if not 0 <= size <= 2048:
                raise ValueError
            form = parse_qs(req.rfile.read(size).decode(), max_num_fields=3)
        except (TypeError, ValueError):
            return req.send_error(400)
        login = req.path == "/login"
        if login and not (
            form.get("username") == ["peer"]
            and hmac.compare_digest(
                form.get("password", [""])[0].encode(), self.password
            )
        ):
            return self.page(
                req, "<strong>Check your username and password.</strong>" + LOGIN, 401
            )
        remember = form.get("remember") == ["on"]
        token = secrets.token_urlsafe(32) if login else ""
        with self.lock:
            self.expiry.pop(self.token(req), None)
            now = time.monotonic()
            if login:
                self.expiry = {k: v for k, v in self.expiry.items() if v > now}
                if len(self.expiry) >= 128:
                    return req.send_error(503)
                self.expiry[token] = now + (WEEK if remember else 12 * 3600)
        attrs = f"{COOKIE}={token}; Path=/; HttpOnly; Secure; SameSite=Lax"
        if not login or remember:
            attrs += f"; Max-Age={WEEK if login else 0}"
        req.send_response(303)
        req.send_header("Set-Cookie", attrs)
        req.send_header("Location", "/" if login else "/login")
        req.send_header("Cache-Control", "no-store")
        req.end_headers()
