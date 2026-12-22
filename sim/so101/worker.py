"""Single-request client for one local SO-101 simulation channel."""

import argparse
import json
import os
from pathlib import Path
import re
import time
import uuid


CHANNELS = Path(__file__).resolve().parent / "Saved" / "channels"


def exchange(channel, raw):
    """Publish atomically. A missing response is never an invitation to replay."""
    key = uuid.uuid4().hex
    temp = channel / (key + ".tmp")
    temp.write_text(raw)
    os.link(temp, channel / (key + ".in"))
    temp.unlink()
    reply = channel / (key + ".out")
    deadline = time.monotonic() + 30
    while not reply.exists():
        if time.monotonic() >= deadline:
            raise TimeoutError("No reply. Pause and contact the coordinator. Do not resend.")
        time.sleep(0.02)
    answer = json.loads(reply.read_text())
    reply.unlink()
    return answer


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("channel")
    parser.add_argument("request")
    args = parser.parse_args()
    if not re.fullmatch("[0-9a-f]{20}", args.channel):
        parser.error("Invalid channel")
    print(json.dumps(exchange(CHANNELS / args.channel, args.request), allow_nan=False))
