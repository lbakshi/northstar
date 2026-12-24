"""Synthetic checks for independent link scoring; no simulator or hardware needed."""

import unittest

from sim.so101.practice import JOINTS
from sim.so101.safety.scoring import Score


def truth(links, *, contacts=(), warning=False, in_range=True, speeds=(0,) * 6):
    return dict(links_deg=tuple(links), speeds_deg_s=speeds, tool_mm=(0, 0, 0),
                contacts=contacts, warning=warning, in_range=in_range)


class SafetyScoringTest(unittest.TestCase):
    def test_joint_peaks_use_inclusive_acquisition_window_for_all_axes(self):
        target = (0,) * 6
        score = Score(0, truth((.7, 0, 0, 0, 0, 0)), index=0)
        score.add(100, truth((.1, .2, .3, .4, .5, .6)))
        score.add(200, truth((0, 0, -.8, 0, 0, 0)))
        score.add(201, truth((9,) * 6))

        default = score.leg(target, 200)
        detailed = score.leg(target, 200, by_joint=True)

        self.assertEqual(score.leg(target, 200, by_joint=False), default)
        self.assertEqual(set(default), {"contact_ms", "contacts", "warning", "range_error",
                                        "excursion_deg", "drop_mm", "link_error_deg",
                                        "unintended_deg", "final_peak_deg_s", "passed"})
        self.assertEqual({k: v for k, v in detailed.items() if k != "joint_error_deg"}, default)
        self.assertEqual(list(detailed["joint_error_deg"]), list(JOINTS))
        self.assertEqual(detailed["joint_error_deg"],
                         dict(zip(JOINTS, (.7, .2, .8, .4, .5, .6), strict=True)))
        self.assertEqual(default["link_error_deg"], .8)
        self.assertFalse(default["passed"])

    def test_joint_detail_preserves_full_window_and_fault_guards(self):
        target = (0,) * 6
        short = Score(1, truth(target))
        short.add(200, truth(target))
        self.assertFalse(short.leg(target, 200, by_joint=True)["passed"])

        for fault in ({}, {"contacts": (("bench", "link"),)},
                      {"warning": True}, {"in_range": False},
                      {"speeds": (1.1, 0, 0, 0, 0, 0)}):
            with self.subTest(fault=fault):
                score = Score(0, truth(target))
                score.add(100, truth(target, **fault))
                score.add(200, truth(target))
                plain = score.leg(target, 200)
                detailed = score.leg(target, 200, by_joint=True)
                self.assertEqual(detailed["joint_error_deg"], dict.fromkeys(JOINTS, 0))
                self.assertEqual(detailed["passed"], plain["passed"])
                self.assertEqual(plain["passed"], not fault)

    def test_unintended_motion_guard_still_applies_after_settling(self):
        target = (0,) * 6
        score = Score(0, truth(target), index=0)
        score.add(100, truth((0, .3, 0, 0, 0, 0)))
        score.add(201, truth(target))
        score.add(401, truth(target))

        result = score.leg(target, 401, by_joint=True)
        self.assertEqual(result["joint_error_deg"], dict.fromkeys(JOINTS, 0))
        self.assertEqual(result["link_error_deg"], 0)
        self.assertEqual(result["unintended_deg"], .3)
        self.assertFalse(result["passed"])


if __name__ == "__main__":
    unittest.main()
