"""Pi renderer integration test. Read only one frame. No ownership or pilot endpoint."""

import base64
from copy import deepcopy
import time
from native import Cockpit


def check():
    c = Cockpit(False)
    try:
        sample = c.request("/live")
        assert sample and sample["state"] in ("Holding", "Stopped")

        def fake(path, data=None):
            assert path == "/live" and data is None
            s = deepcopy(sample)
            s["ms"] = s["capture"] = int(time.time() * 1000)
            return s

        c.request = fake
        calls = []
        c.p.post = calls.append
        c.p.lease = "offline"

        def click(k):
            x, y, w, h = c.buttons[k]
            return c.interact(dict(action="click", x=x + w // 2, y=y + h // 2))

        sample.update(state="Stopped", generation="", busy=[2])
        c.interact(dict(action="observe"))
        assert "resume" in c.buttons and "send" not in c.buttons
        sample["faults"][0] = True
        c.interact(dict(action="observe"))
        assert "resume" not in c.buttons
        sample["faults"][0] = False
        sample.update(state="Holding", generation="mock", busy=[])
        r = c.interact(dict(action="observe"))
        assert len(base64.b64decode(r["image"])) < 600000
        assert "send" not in c.buttons
        c.interact(dict(action="click", x=400, y=320))
        assert c.first
        click("resetPins")
        assert not c.first
        d = [1, 0, 0, 0, 0, 0]
        c.interact(dict(action="draft", rows=[d, [-n for n in d]]))
        assert "preview" in c.buttons and "send" not in c.buttons
        result = click("preview")
        assert "V3 min Z" in result["text"] and "Preview 02" in result["text"]
        assert not calls
        print(
            [
                line
                for line in result["text"].splitlines()
                if "Preview" in line or "V3 min" in line
            ]
        )
        click("send")
        assert [m["action"] for m in calls] == ["move"] and "send" not in c.buttons
        c.p.stop("end of offline test")
        assert calls[-1] == {"action": "stop"}
        print("Rust screenshot, pin, draft, preview, simulated Send and stop passed")
    finally:
        c.renderer.terminate()
        c.renderer.wait()


if __name__ == "__main__":
    check()
