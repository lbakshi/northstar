"""Synthetic nominal-frame environment recognition checks; no saved captures."""

import unittest

from coordination.astra.environment_match import recognize


def landmarks():
    return [[x * 40, y * 40, 25, (x * 37 + y * 11) % 256,
             (x * 7 + y * 43) % 256, (x * 31 + y * 29) % 256, 1000]
            for y in range(4) for x in range(5)]


def views(rows, *, second=True):
    result = [{"eye": [0, -100, 150], "rows": rows}]
    if second:
        result.append({"eye": [20, -100, 150], "rows": rows})
    return result


class EnvironmentMatchTests(unittest.TestCase):
    def test_return_visit_and_moved_object(self):
        saved = landmarks()
        self.assertEqual(recognize({"bench": saved}, views(saved))["environment"], "bench")
        moved = [row.copy() for row in saved]
        for row in moved[:3]:
            row[0] += 18
        result = recognize({"bench": saved}, views(moved))
        self.assertEqual(result["status"], "recognized")
        self.assertGreaterEqual(result["confidence"], 0.7)

    def test_changed_majority_requires_two_separated_overlapping_views(self):
        saved = landmarks()
        changed = [row.copy() for row in saved]
        anchors = {0, 4, 15, 19}
        for index, row in enumerate(changed):
            if index not in anchors:
                row[0] += 12
        result = recognize({"bench": saved}, views(changed))
        self.assertEqual(result["status"], "distinct")
        self.assertGreaterEqual(result["confidence"], 0.8)
        self.assertEqual(recognize({"bench": saved}, views(changed, second=False))["status"],
                         "inconclusive")
        same_eye = views(changed)
        same_eye[1]["eye"] = same_eye[0]["eye"]
        self.assertEqual(recognize({"bench": saved}, same_eye)["status"], "inconclusive")
        inconsistent = views(changed) + [{"eye": [40, -100, 150], "rows": saved}]
        self.assertEqual(recognize({"bench": saved}, inconsistent)["status"],
                         "inconclusive")
        lighting = [row.copy() for row in saved]
        for index, row in enumerate(lighting):
            if index not in anchors:
                row[3:6] = [(color + 128) % 256 for color in row[3:6]]
        self.assertEqual(recognize({"bench": saved}, views(lighting))["status"],
                         "inconclusive")

    def test_ambiguous_twins_and_partial_coverage_are_inconclusive(self):
        saved = landmarks()
        self.assertEqual(recognize({"a": saved, "b": saved}, views(saved))["status"],
                         "inconclusive")
        self.assertEqual(recognize({"a": saved}, views(saved[:6]))["status"],
                         "inconclusive")
        self.assertEqual(recognize({"a": saved}, views(saved[::3]))["status"],
                         "inconclusive")

    def test_disjoint_or_shifted_alignment_cannot_create_environment(self):
        saved = landmarks()
        distant = [[row[0] + 1000, *row[1:]] for row in saved]
        shifted = [[row[0] + 20, row[1] + 20, *row[2:]] for row in saved]
        self.assertEqual(recognize({"a": saved}, views(distant))["status"],
                         "inconclusive")
        self.assertEqual(recognize({"a": saved}, views(shifted))["status"],
                         "inconclusive")

    def test_every_candidate_must_be_reliably_comparable_for_distinct(self):
        saved = landmarks()
        changed = [row.copy() for row in saved]
        anchors = {0, 4, 15, 19}
        for index, row in enumerate(changed):
            if index not in anchors:
                row[0] += 12
        far = [[row[0] + 1000, *row[1:]] for row in saved]
        self.assertEqual(recognize({"a": saved, "unknown": far}, views(changed))["status"],
                         "inconclusive")
        self.assertEqual(recognize({}, views(changed))["status"], "inconclusive")

    def test_small_patch_cannot_identify_large_map(self):
        saved = [[x * 40, y * 40, 25, x * 20, y * 20, 100, 1000]
                 for y in range(10) for x in range(10)]
        patch = [saved[i] for i in (0, 1, 2, 9, 10, 11, 50, 51, 52, 90, 91, 99)]
        self.assertEqual(recognize({"large": saved}, views(patch))["status"],
                         "inconclusive")


if __name__ == "__main__":
    unittest.main()
