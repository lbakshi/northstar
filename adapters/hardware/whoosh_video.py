"""Optional external receiver. Never select the Mac's default camera."""
import base64
import subprocess
import time


def capture(receiver):
    if not receiver.strip() or receiver.isdecimal() or ":" in receiver or receiver.lower() in ("default", "none"):
        raise ValueError("supply the external receiver's AVFoundation name")
    result = subprocess.run([
        "ffmpeg", "-nostdin", "-loglevel", "error", "-f", "avfoundation",
        "-framerate", "30", "-i", receiver + ":none", "-frames:v", "1",
        "-c:v", "mjpeg", "-f", "image2pipe", "pipe:1"
    ], capture_output=True, timeout=5, check=True)
    if not result.stdout.startswith(b"\xff\xd8") or not result.stdout.endswith(b"\xff\xd9"):
        raise ValueError("incomplete receiver frame")
    return dict(receiver=receiver, received_unix_ns=time.time_ns(),
                jpeg_base64=base64.b64encode(result.stdout).decode("ascii"))
