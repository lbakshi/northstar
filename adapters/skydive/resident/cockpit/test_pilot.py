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


class Exploration(unittest.TestCase):
    def test_gap_reports_sample_interval_and_age_separately(self):
        from exploration import Guard
        s = sample("a", 0)
        g = Guard(s, D)
        self.assertIsNone(g.check(s, 180))
        self.assertIn("interval 0 ms, age 181 ms", g.check(s, 181))
        self.assertIn("interval 181 ms, age 2 ms", g.check(dict(s, ms=s["ms"] + 181), 2))
        self.assertIn("interval -1 ms", g.check(dict(s, ms=s["ms"] - 1), 2))


    def test_stop_clears_queue_before_watch_or_next_move(self):
        for fault in ("load", "current", "reverse", "drift", "overshoot", "gap"):
            case = Controls()
            case.setUp()
            case.start()
            p = case.p
            s = sample("b", 3, state="Moving")
            if fault == "gap":
                p.pending["guard"].stamp -= 200
            else:
                row, joint, value = dict(
                    load=(2, 0, 96),
                    current=(4, 2, 6),
                    reverse=(0, 0, -3),
                    drift=(0, 1, 5),
                    overshoot=(0, 0, 15),
                )[fault]
                s["row"][row][joint] = value
            p.update(s, "A")
            p.update(s, "A")
            self.assertEqual(case.actions(), ["move", "stop"])
            self.assertFalse(p.rows)
            self.assertIn("Guard", p.notice)

    def test_effort_notice_captures_trigger_sample(self):
        case = Controls()
        case.setUp()
        case.start()
        s = sample("b", 4, state="Moving")
        s["row"][2][5] = 36
        s["row"][4][5] = 6
        case.p.update(s, "A")
        self.assertEqual(case.actions(), ["move", "stop"])
        self.assertEqual(
            case.p.notice,
            f"Guard: J6 effort excursion at {s['ms']} ms "
            "load 0->36 current 0->6 position 0 goal 0",
        )

    def test_load_direction_bit(self):
        from exploration import Guard

        for before, after, peak in [
            (0, 1048, 24),
            (1048, 0, 24),
            (24, 1048, 48),
            (48, 1072, 96),
            (1024, 1120, 96),
            (1024, 0, 0),
        ]:
            s = sample()
            s["row"][2][5] = before
            g = Guard(s, [0, 0, 0, 0, 0, 12])
            s["row"][2][5] = after
            self.assertEqual(bool(g.check(s, 0)), peak >= 96)
            self.assertEqual(g.peak, peak)
        for bad in (-1, 1001, 2048, None):
            s = sample()
            g = Guard(s, D)
            s["row"][2][1] = bad
            self.assertEqual(g.check(s, 0), "J2 invalid load")

    def test_shoulder_support_offset_before_ack(self):
        from exploration import Guard

        s = sample()
        s["row"][0][1] = 2724
        s["row"][1] = [0, 2718, 0, 0, 0, 0]
        g = Guard(s, [0, -8, 0, 0, 0, 0])
        s["ms"] += 100
        self.assertIsNone(g.check(s, 0))
        s["row"][1][1] = 2710
        s["ms"] += 40
        self.assertIsNone(g.check(s, 0))
        s["row"][2][1] = 44
        s["ms"] += 119
        self.assertIsNone(g.check(s, 0))
        s["ms"] += 1
        self.assertEqual(g.check(s, 0), "J2 tracking stalled")

    def test_stalled_axis_despite_other_progress(self):
        from exploration import Guard

        for rise, delay in [(40, 120), (0, 240)]:
            s = sample()
            g = Guard(s, [10, 10, 0, 0, 0, 0])
            s["row"][1] = g.target
            s["row"][2] = [0, rise, 0, 0, 0, 0]
            self.assertIsNone(g.check(s, 0))
            for elapsed in range(40, delay + 1, 40):
                s["ms"] += 40
                s["row"][0][0] += 1
                result = g.check(s, 0)
                if elapsed < delay:
                    self.assertIsNone(result)
            self.assertEqual(result, "J2 tracking stalled")


if __name__ == "__main__":
    unittest.main()
