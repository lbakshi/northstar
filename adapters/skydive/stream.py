"""Same-origin WebSocket. One metadata header and raw JPEG per binary message."""

import base64
import json
import select
import socket
import time

from websockets.frames import Frame, Opcode
from websockets.server import ServerProtocol, Request
from websockets.protocol import State
from websockets.exceptions import WebSocketException


def packet(sample):
    meta = sample.copy()
    jpeg = base64.b64decode(meta.pop("image").split(",", 1)[1], validate=True)
    return json.dumps(meta, separators=(",", ":")).encode() + b"\n" + jpeg


def pilot_reply(handler, link, payload):
    """Use the same session, window ownership and command checks as POST."""
    data = json.loads(payload)
    if not isinstance(data, dict) or type(data.get("seq")) is not int:
        raise ValueError("Missing sequence")
    seq = data.pop("seq")
    window = data.pop("window", "")
    if not handler.local_host() or not handler.stream_allowed():
        raise ValueError("Session ended")
    if not isinstance(window, str) or not window or len(window) > 64:
        raise ValueError("Invalid pilot window")
    try:
        result = link.command(data, ("peer" if handler.remote else "local", window))
        return json.dumps(dict(seq=seq, ok=True, message=result))
    except (KeyError, TypeError, IndexError, ValueError) as exc:
        return json.dumps(dict(seq=seq, ok=False, message=str(exc)))


def serve(handler, link):
    # BaseHTTPRequestHandler has already consumed the upgrade headers. Feed
    # the handshake to the same protocol parser that handles control frames.
    if (
        handler.headers.get("Origin") != handler.origin()
        or handler.headers.get("Upgrade", "").lower() != "websocket"
    ):
        return handler.send_error(403)
    handler.close_connection = True
    sock = handler.connection
    sock.settimeout(2)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    protocol = ServerProtocol(origins=[handler.origin()], max_size=1024)

    def flush():
        for data in protocol.data_to_send():
            if data:
                sock.sendall(data)

    try:
        headers = b"".join(
            f"{k}: {v}\r\n".encode("latin1") for k, v in handler.headers.items()
        )
        protocol.receive_data(handler.raw_requestline + headers + b"\r\n")
        events = protocol.events_received()
        if len(events) != 1 or not isinstance(events[0], Request):
            return handler.send_error(400)
        protocol.send_response(protocol.accept(events[0]))
        flush()
        last = None
        pending = {}
        while protocol.state is State.OPEN and handler.stream_allowed():
            # Limit unrendered traffic. A slow viewer skips to the newest
            # observation instead of accumulating a queue of historical poses.
            if pending and time.monotonic() - min(pending.values()) > 3:
                break
            if len(pending) < 2:
                with link.updated:
                    sample = link.sample
                if sample is not None and sample is not last:
                    last = sample
                    if 0 <= time.time() * 1000 - sample["capture"] < 750:
                        protocol.send_binary(packet(dict(sample, pilot_socket=True)))
                        pending[str(sample["capture"]).encode()] = time.monotonic()
                        flush()
            # Service pointer updates and releases between camera frames.
            if select.select([sock], [], [], 0.005)[0]:
                data = sock.recv(1024)
                if not data:
                    break
                protocol.receive_data(data)
                for event in protocol.events_received():
                    if isinstance(event, Frame) and event.opcode == Opcode.TEXT:
                        payload = bytes(event.data)
                        if payload.isdigit():
                            pending.pop(payload, None)
                        elif event.fin:
                            reply = pilot_reply(handler, link, payload)
                            protocol.send_text(reply.encode())
                        else:
                            raise ValueError("Fragmented pilot message")
                flush()
        if protocol.state is State.OPEN:
            protocol.send_close(1001)
            flush()
    except (WebSocketException, OSError, ValueError):
        return
