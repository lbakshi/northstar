"""Guest entry and authentication on the existing HTTPS gateway only."""
from http.cookies import SimpleCookie, CookieError
import threading
import time
from ownership import access_post

context = threading.local()

LANDING = b"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Northstar | Pilot invitation</title>
<style>body{font:17px system-ui;max-width:440px;margin:12vh auto;padding:24px;color:#173d34;background:#f4f6f3}
button{font:inherit;background:#123e34;color:white;border:0;border-radius:6px;padding:12px 18px}small{letter-spacing:2px}</style>
<small>NORTHSTAR / SO-101</small><h1>Take the controls</h1>
<p>This invitation grants one browser tab control of a physical arm for up to 30 minutes.
Keep the cockpit visible. Check the camera, path and people around the arm before moving.</p>
<p>Accepting sends no movement. Closing the tab ends control after 10 seconds.</p>
<button>Accept invitation</button><p role="alert"></p><script src="/accept.js"></script>"""
CLAIM = b"""const token=location.hash.slice(1),button=document.querySelector('button')
history.replaceState(null,'','/invite')
button.onclick=async()=>{
  button.disabled=true
  try{
    const r=await fetch('/accept',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op:'accept',token})})
    const data=await r.json()
    if(!r.ok) throw Error(data.error)
    location.replace('/#agent')
  }catch(e){document.querySelector('[role=alert]').textContent=e.message;button.disabled=false}
}"""


def gateway(base, rpc):
    class Guest(base):
        def session(self):
            try:
                cookies = SimpleCookie(self.headers.get("Cookie",""))
                item = cookies.get("__Host-northstar-pilot")
                return item.value if item and len(item.value)==43 else None
            except CookieError:
                return None

        def stream_allowed(self):
            if not self.local_host() or not self.secure():
                return False
            token = self.session()
            if token:
                if time.monotonic() >= getattr(self, "check_at", 0):
                    try:
                        self.valid = rpc(role="guest",session=token,access={"op":"valid"})["valid"]
                    except (OSError, ValueError, KeyError):
                        self.valid = False
                    self.check_at = time.monotonic()+1
                if self.valid:
                    context.session = token
                    return True
            context.session = None
            return super().stream_allowed()

        def do_GET(self):
            if self.path not in ("/invite", "/accept.js"):
                return super().do_GET()
            if not self.local_host() or not self.secure():
                return self.send_error(403)
            page = self.path == "/invite"
            body = LANDING if page else CLAIM
            self.send_response(200)
            self.send_header("Content-Type","text/html" if page else "text/javascript")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.path == "/accept" and self.secure():
                def claim(data):
                    if data.get("op") != "accept":
                        raise ValueError("Expected invite")
                    return rpc(role="guest",access=data)
                return access_post(self,claim)
            return super().do_POST()
    return Guest
