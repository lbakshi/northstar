"""Replace this process with a paired SSH session. Stdout carries only BGRA."""
import os
import shlex
import subprocess

remote = """
import sys
from picamera2 import Picamera2
with Picamera2() as camera:
    camera.configure(camera.create_video_configuration(
        main={"format":"XRGB8888", "size":(640,480)}, controls={"FrameRate":12}))
    camera.start()
    while True:
        frame = camera.capture_array()[:480,:640].copy()
        frame[:,:,3] = 255
        sys.stdout.buffer.write(frame.tobytes())
"""

if __name__ == "__main__":
    host = os.environ.get("CANOPY_PI_HOST", "pi")
    args = ["ssh", "-T", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes",
            "-oConnectTimeout=5", "-oServerAliveInterval=3", "-oServerAliveCountMax=2"]
    usb = os.environ.get("CANOPY_PI_USB")
    if usb:
        config = subprocess.check_output(["ssh", "-G", host], text=True)
        name = next(line.split()[1] for line in config.splitlines() if line.startswith("hostname "))
        args += ["-oHostname=" + usb, "-oHostKeyAlias=" + name]
        if os.environ.get("CANOPY_PI_INTERFACE"):
            args += ["-B", os.environ["CANOPY_PI_INTERFACE"]]
    # Unreal can merge child diagnostics into its binary pipe.
    os.dup2(os.open(os.devnull, os.O_WRONLY), 2)
    os.execvp("ssh", args + [host, "python3 -u -c " + shlex.quote(remote)])
