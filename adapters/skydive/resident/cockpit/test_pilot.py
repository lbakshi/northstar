import math
import time
import unittest
from pilot import NAMES, Pilot, triangulate

D = [10, 0, 0, 0, 0, 0]


def sample(gen="a", count=0, **extra):
    now = int(time.time() * 1000)
    row = [count, 0, 0, 0, 0, 0]
    s = dict(
        id="sim",
        pilot=True,
        generation=gen,
        capture=now,
        ms=now,
        image="data:image/jpeg;base64,abc",
        faults=[False] * 6,
        torque=[1] * 6,
        busy=[],
        row=[row, row, [0] * 6, [30] * 6, [0] * 6],
        bounds=[[-15, 15]] * 6,
        state="Holding",
        result="Settled · measured Δ 10",
    )
    return dict(s, **extra)


class Controls(unittest.TestCase):
    def setUp(self):
        self.calls = []
        profile = dict(
            arm_id="sim", saved={n: dict(range_min=-100, range_max=100) for n in NAMES}
        )
        self.p = Pilot(dict(profile=profile), self.calls.append)
        self.p.update(sample(), "A")

    def start(self):
        p = self.p
        p.draft([D, [-n for n in D]])
        p.click("send", p.key())
        p.click("preview", p.key())
        self.assertEqual(self.calls, [])
        p.click("send", p.key())
        self.assertEqual(self.actions(), ["move"])

    def actions(self):
        return [m["action"] for m in self.calls]

    def test_sequence(self):
        self.start()
        p = self.p
        p.update(sample("b", 4, state="Moving"), "A")
        p.update(sample("b", 10, state="Checking"), "A")
        self.assertEqual(self.actions(), ["move", "watch"])
        p.update(sample("b", 10), "A")
        self.assertEqual(self.actions(), ["move", "watch", "move"])
        p.update(sample("c", 0), "A")
        self.assertFalse(p.pending)
        self.assertFalse(p.rows)

    def test_interlocks(self):
        for changes in [
            dict(torque=[0] * 6),
            dict(faults=[True] * 6),
            dict(id="wrong"),
            dict(busy=[0]),
            dict(capture=1),
            dict(ms=1),
            dict(result="Resume"),
            dict(result="Settled · measured Δ No measured change"),
            dict(dragging=1),
            dict(bounds=[[0, 0]] * 6),
            dict(row=[[-1] * 6] + sample("b", 10)["row"][1:]),
        ]:
            with self.subTest(changes=changes):
                self.setUp()
                self.start()
                self.p.update(sample("b", 10, **changes), "A")
                self.assertEqual(self.actions(), ["move", "stop"])
                self.assertFalse(self.p.pending)

    def test_wrong_goal(self):
        self.start()
        self.p.update(sample("b", 9), "A")
        self.assertEqual(self.actions(), ["move", "stop"])

    def test_stop_cancels(self):
        self.start()
        self.p.click("stop", None)
        self.p.update(sample("b", 10), "A")
        self.assertEqual(self.actions(), ["move", "stop"])

    def test_handoff(self):
        self.start()
        self.p.update(sample("b", 10), None)
        self.assertEqual(self.actions(), ["move"])
        self.p.draft([D])
        self.assertFalse(self.p.rows)

    def test_stop_has_feedback_without_generation(self):
        self.start()
        self.p.update(sample("", state="Stopped", busy=[2]), "A")
        self.assertTrue(self.p.paired())
        self.assertFalse(self.p.pending)
        self.assertFalse(self.p.ready())
        self.assertEqual(self.actions(), ["move"])
        self.p.click("resume", self.p.key())
        self.assertEqual(self.actions(), ["move", "resume"])
        self.p.update(sample(""), "A")
        self.assertFalse(self.p.ready())

    def test_bounds(self):
        for rows in [[D, D], [[True] * 6], [[1]], [[0] * 6], []]:
            self.p.draft(rows)
            self.assertFalse(self.p.rows)

    def test_freshness(self):
        for delay in [-1, 26, 701]:
            s = sample()
            s["ms"] -= delay
            if delay == -1:
                s["ms"] += 1000
            self.p.update(s, "A")
            self.assertFalse(self.p.ready())

    def test_pin(self):
        first = ((0, 0, 0), (0, 0, 1))
        with self.assertRaises(ValueError):
            triangulate(first, first)
        self.assertEqual(
            triangulate(
                first, ((20, 0, 0), (-1 / math.sqrt(26), 0, 5 / math.sqrt(26)))
            )[0],
            (0, 0, 100),
        )


if __name__ == "__main__":
    unittest.main()
