"""One dedicated, sandboxed Chromium tab. No desktop capture or remote debugging."""

import base64
import json
import os
from pathlib import Path
import socket
import sys
import time
import urllib.request
from urllib.parse import urlsplit
from concurrent.futures import ThreadPoolExecutor

ROOT = Path.home() / "astra-resident"
SOCK = ROOT / "view.sock"
LIVE = Path("/dev/shm") / ("astra-" + str(os.getuid()))
WATCH = "https://skydive-watch.northstar-bench.workers.dev/frame"
ORIGIN = "http://127.0.0.1:8765"


def receive():
    LIVE.mkdir(mode=0o700, exist_ok=True)
    if (
        LIVE.is_symlink()
        or LIVE.stat().st_uid != os.getuid()
        or LIVE.stat().st_mode & 0o077
    ):
        raise PermissionError()
    for line in sys.stdin:
        data = json.loads(line)
        data["pilot"] = False
        tmp = LIVE / "incoming"
        tmp.write_text(json.dumps(data))
        tmp.replace(LIVE / "sample")


def publish(data, stamp):
    key = (ROOT / "writer").read_text().strip()
    req = urllib.request.Request(
        WATCH,
        data=data,
        method="PUT",
        headers={
            "User-Agent": "Northstar-Skydive/1.0",
            "Authorization": "Bearer " + key,
            "Content-Type": "image/jpeg",
            "X-Captured": str(stamp),
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=4) as response:
            if response.status != 204:
                print("unexpected upload response", response.status)
    except OSError as exc:
        print("publication unavailable", type(exc).__name__, getattr(exc, "code", None))


def mirror(route):
    request = route.request
    if request.method != "GET" or not request.url.startswith(ORIGIN + "/"):
        return route.abort()
    path = urlsplit(request.url).path[1:] or "index.html"
    if "/" in path or path.startswith("."):
        return route.abort()
    if path == "live":
        try:
            data = json.loads((LIVE / "sample").read_text())
            if not all(
                0 <= time.time() * 1000 - data[k] < 2000 for k in ["ms", "capture"]
            ):
                data = None
            if data:
                data["pilot"] = False
        except (OSError, ValueError, KeyError):
            data = None
        return (
            route.fulfill(json=data)
            if data
            else route.fulfill(body="null", content_type="application/json")
        )
    if path == "link":
        return route.fulfill(json="Waiting for fresh paired feed")
    if path != "index.html":
        return route.abort()
    file = ROOT / "observer.html"
    if not file.is_file():
        return route.fulfill(status=404)
    return route.fulfill(path=file)


def capture(session):
    result = session.send(
        "Page.captureScreenshot", dict(format="jpeg", quality=67, optimizeForSpeed=True)
    )
    return result["data"]


def interact(page, session, op):
    if op["action"] == "click":
        x, y = op["x"], op["y"]
        if not (0 <= x < 1200 and 0 <= y < 820):
            raise ValueError()
        if page.url.endswith("/#agent"):
            # Do not let the dedicated tab leave its single permitted route.
            if not page.evaluate("(p)=>!document.elementFromPoint(p.x,p.y)?.closest('#human-view')",dict(x=x,y=y)):
                raise ValueError("Use Human on a separate browser")
        page.mouse.click(x, y)
    elif op["action"] == "draft" and page.url.endswith("/#agent"):
        rows = op["rows"]
        if not 1 <= len(rows) <= 24 or not all(
            len(row) == 6 and all(type(x) is int for x in row) for row in rows
        ):
            raise ValueError("Expected six offsets per row")
        # Paste into the same UI that validates operator drafts. No Send.
        field = page.locator("#move-list input").first
        draft_text = "\n".join(" ".join(map(str,row)) for row in rows)
        field.evaluate("""(field,text)=>{
            const data=new DataTransfer()
            data.setData('text/plain',text)
            field.dispatchEvent(new ClipboardEvent('paste',{clipboardData:data,bubbles:true,cancelable:true}))
        }""",draft_text)
    elif op["action"] != "observe":
        raise ValueError()
    return dict(
        text=page.locator("body").inner_text(timeout=3000)[:6000],
        image=capture(session),
    )


def serve(local=False):
    from playwright.sync_api import sync_playwright

    SOCK.unlink(missing_ok=True)
    with (
        socket.socket(socket.AF_UNIX) as server,
        sync_playwright() as pw,
        ThreadPoolExecutor(1) as pool,
    ):
        server.bind(str(SOCK))
        server.listen(2)
        server.settimeout(0.01)
        browser = pw.chromium.launch(
            executable_path="/usr/bin/chromium",
            chromium_sandbox=True,
            args=[
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--disable-background-networking",
                "--disable-gpu-compositing",
                "--disable-gpu-rasterization",
            ],
        )
        page = browser.new_page(
            viewport={"width": 1200, "height": 820},
            accept_downloads=False,
            service_workers="block",
        )
        page.on("pageerror", lambda e: print("page error", str(e)[:140]))
        if local:
            origin = "http://127.0.0.1:18765"
            def allow(route):
                if route.request.url.startswith(origin + "/"):
                    return route.continue_()
                return route.abort()
            page.context.route("**/*", allow)
            target = origin + "/#agent"
        else:
            page.context.route("**/*", mirror)
            target = ORIGIN + "/"
        page.goto(target, timeout=60000)
        session = page.context.new_cdp_session(page)
        print("observer ready", page.title())
        next_frame = 0
        upload = None
        while page.url == target:
            page.wait_for_timeout(100)
            try:
                client, _ = server.accept()
            except TimeoutError:
                client = None
            if client:
                with client:
                    client.settimeout(6)
                    try:
                        result = interact(page, session, json.loads(client.recv(2048)))
                        client.sendall(json.dumps(result).encode())
                    except Exception as exc:
                        print("browser request failed", type(exc).__name__)
            if time.monotonic() >= next_frame and (upload is None or upload.done()):
                stamp = int(time.time() * 1000)
                data = base64.b64decode(capture(session))
                if page.url != target:
                    break
                upload = pool.submit(publish, data, stamp)
                next_frame = time.monotonic() + 2


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] == ["receive"]:
        receive()
    elif sys.argv[1:] == ["local"]:
        serve(local=True)
    elif sys.argv[1:] == ["serve"]:
        serve()
