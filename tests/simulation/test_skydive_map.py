"""Synthetic, offline checks for advisory Live map context."""

import json
import unittest

from adapters.skydive.astra_map import planning_context


NOW = 1_700_000_000_020


def snapshot():
    return {
        "schema": "skydive-map-v1", "device_id": "SO-101", "frame": "nominal_arm_base_mm",
        "capture_ms": NOW - 10,
        "points": [[1, 2, 3, NOW - 100], [2, 2, 3, NOW - 100],
                   [1, 3, 3, NOW - 10], [20, 25, 4, NOW - 10]],
        "patches": [[0, 1, 2]],
        "objects": [{"kind": "red", "indices": [2, 3]}],
        "motion_permitted": False,
    }


def sample():
    return {"id": "SO-101", "capture": NOW}


class LiveMapContextTests(unittest.TestCase):
    def test_historical_cues_and_ages_never_certify_clearance(self):
        result = planning_context(snapshot(), sample())
        self.assertTrue(result["available"])
        self.assertFalse(result["motion_permitted"])
        self.assertEqual(result["status"], "historical_uncalibrated")
        self.assertEqual(result["latest_age_ms"], 10)
        self.assertEqual(result["point_count"], 4)
        self.assertEqual(result["surface_count"], 1)
        self.assertEqual(result["surface_sample"][0]["center_mm"], [1.3, 2.3, 3.0])
        self.assertEqual(result["candidate_sample"][0]["kind"], "red")
        self.assertEqual(result["candidate_sample"][0]["center_mm"], [10.5, 14.0, 3.5])
        self.assertEqual(result["point_sample"][0]["age_ms"], 100)
        self.assertEqual(result["point_sample"][-1]["age_ms"], 10)
        self.assertIn("unobserved_space", result["unknown_areas"])
        self.assertNotIn("clearance", json.dumps(result))

    def test_empty_map_is_explicitly_unknown(self):
        value = snapshot()
        value.update(points=[], patches=[], objects=[])
        result = planning_context(value, sample())
        self.assertTrue(result["available"])
        self.assertEqual(result["point_count"], 0)
        self.assertEqual(result["point_sample"], [])
        self.assertEqual(len(result["unknown_areas"]), 3)

    def test_unpaired_future_or_simulated_snapshots_are_unavailable(self):
        for change in ({"device_id": "another-arm"}, {"capture_ms": NOW + 1},
                       {"schema": "other"}, {"frame": "camera_mm"},
                       {"motion_permitted": True}):
            with self.subTest(change=change):
                value = snapshot() | change
                self.assertEqual(planning_context(value, sample())["available"], False)
        self.assertFalse(planning_context(snapshot(), sample() | {"simulation": True})["available"])
        self.assertFalse(planning_context(snapshot(), sample() | {"simulation": 1})["available"])
        self.assertFalse(planning_context(snapshot(), {"id": "SO-101", "capture": NOW - 11})["available"])
        self.assertFalse(planning_context(snapshot(), {"id": "SO-101", "capture": 10**1000})["available"])

    def test_invalid_geometry_and_extra_fields_are_unavailable(self):
        changes = [
            {"points": [[float("nan"), 0, 0, NOW - 10]]},
            {"points": [[3001, 0, 0, NOW - 10]]},
            {"points": [[0, 0, 0, NOW + 1]]},
            {"points": [[0, 0, 0, True]]},
            {"patches": [[0, 0, 1]]},
            {"patches": [[0, 1, 4]]},
            {"objects": [{"kind": "unknown", "indices": [0]}]},
            {"objects": [{"kind": "red", "indices": [0, 0]}]},
            {"objects": [{"kind": "red", "indices": []}]},
            {"points": [[0, 0, 0, NOW - 10]] * 4097},
            {"patches": [[0, 1, 2]] * 4097},
            {"objects": [{"kind": "red", "indices": [0]}] * 13},
            {"unexpected": "raw image or arbitrary text"},
        ]
        for change in changes:
            with self.subTest(change=list(change)):
                result = planning_context(snapshot() | change, sample())
                self.assertEqual(result,
                                 {"available": False, "motion_permitted": False,
                                  "reason": "invalid_or_unpaired_map",
                                  "unknown_areas": ["unobserved_space", "occluded_space",
                                                    "outside_sampled_surfaces"]})

    def test_large_valid_map_has_bounded_representatives(self):
        value = snapshot()
        value["points"] = [[i % 100, i // 100, 0, NOW - 10] for i in range(4096)]
        value["patches"] = [[0, i, i + 1] for i in range(1, 4095)]
        value["objects"] = [{"kind": "neutral", "indices": [i]} for i in range(12)]
        result = planning_context(value, sample())
        self.assertTrue(result["available"])
        self.assertEqual(result["point_count"], 4096)
        self.assertEqual(len(result["point_sample"]), 8)
        self.assertEqual(len(result["surface_sample"]), 4)
        self.assertEqual(len(result["candidate_sample"]), 12)
        self.assertLess(len(json.dumps(result)), 5000)


if __name__ == "__main__":
    unittest.main()
