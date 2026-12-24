"""Extract only the JPEG and its clock from already acquired observations."""
import base64
import json
from http.client import HTTPConnection

from interfaces.observations.camera import Exposure


def skydive(camera, sample):
    # /live on the Pi link includes its identity. The local file route validates
    # the arm ID server-side and omits it in its response.
    if sample.get("id", camera.vehicle_id) != camera.vehicle_id:
        raise ValueError("Wrong arm")
    prefix = "data:image/jpeg;base64,"
    image = sample["image"]
    if type(image) is not str or not image.startswith(prefix):
        raise ValueError("Expected Skydive JPEG")
    return Exposure(camera, sample["capture"], "capture",
                    base64.b64decode(image[len(prefix):], validate=True))


def whoosh(camera, sample):
    if sample["vehicle_id"] != camera.vehicle_id:
        raise ValueError("Wrong scout")
    frame = sample["fpv_frame"]
    if not frame or type(frame["received_unix_ns"]) is not int:
        raise ValueError("Missing FPV frame or receipt time")
    return Exposure(camera, frame["received_unix_ns"] // 1_000_000, "receipt",
                    base64.b64decode(frame["jpeg_base64"], validate=True))


def read_skydive(camera, port=8765):
    """GET only from local Skydive. No redirects, peer credentials or camera opening."""
    client = HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        client.request("GET", "/live")
        response = client.getresponse()
        if response.status != 200:
            raise ValueError("Skydive unavailable")
        sample = json.loads(response.read(12_000_001))
        return skydive(camera, sample) if sample else None
    finally:
        client.close()
