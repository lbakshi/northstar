"""Publish paired observations from an existing acquisition worker."""
import base64
import json
import os
from pathlib import Path
import tempfile


def publish(path, arm_id, telemetry_ms, capture_ms, row, faults, jpeg):
    """One writer per arm. Both timestamps are original Unix milliseconds."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(id=arm_id, ms=telemetry_ms, capture_ms=capture_ms,
                   row=row, faults=faults, jpeg=base64.b64encode(jpeg).decode("ascii"))
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        try:
            stream.write(json.dumps(payload, allow_nan=False).encode())
            stream.close()
            os.replace(stream.name, path)
        finally:
            Path(stream.name).unlink(missing_ok=True)
