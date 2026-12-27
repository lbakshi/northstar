"""Send GET-only Skydive data over a pinned SSH pipe. No return path to pilot."""

import json
import sys
import time
import urllib.request


def get(path):
    with urllib.request.urlopen("http://127.0.0.1:8765/" + path, timeout=2) as res:
        if res.geturl() != "http://127.0.0.1:8765/" + path:
            raise ValueError("unexpected redirect")
        return res.read()


if __name__ == "__main__":
    if sys.argv[1:] == ["feed"]:
        while True:
            try:
                sample = json.loads(get("live"))
                if sample:
                    sample["pilot"] = False
                    print(json.dumps(sample), flush=True)
            except BrokenPipeError:
                break
            except (ValueError, OSError):
                pass
            time.sleep(0.32)
    else:
        raise SystemExit("expected feed")
