"""Private map restoration for a read-only Live viewer."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from adapters.skydive import saved_scene
from adapters.skydive.environment_agent import library_at, locked
from adapters.skydive.task_scene import bench_store


STAMP = 1_700_000_000_000
ROWS = [[12.5, -4, 80, 24, 92, 167, STAMP],
        [17, -2, 78, 61, 111, 191, STAMP + 600]]
ENV = "a" * 16


class SavedSceneTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.library = library_at(self.root)

    def test_single_compatible_archive_uses_original_captures_and_stays_passive(self):
        self.library.save(ENV, ROWS)
        with patch.object(saved_scene.Replica, "configured", side_effect=AssertionError):
            result = saved_scene.snapshot(self.root)
        self.assertEqual(result["status"], "saved")
        self.assertEqual(result["sync"], "local")
        self.assertEqual(result["scene"], dict(
            device_id=bench_store(self.root).identity["device_id"],
            frame="nominal_arm_base_mm", capture_ms=STAMP + 600,
            points=ROWS, patches=[], objects=[]))
        self.assertNotIn("workspace", json.dumps(result))
        self.assertNotIn("calibration", json.dumps(result))

    def test_legacy_cache_only_when_no_versioned_history_exists(self):
        bench_store(self.root).save(ROWS)
        self.assertEqual(saved_scene.snapshot(self.root)["scene"]["points"], ROWS)
        self.library.save(ENV, ROWS)
        self.library.clear()
        result = saved_scene.snapshot(self.root)
        self.assertEqual(result["status"], "empty")
        self.assertIsNone(result["scene"])

    def test_multiple_candidates_fail_closed(self):
        self.library.save(ENV, ROWS)
        self.library.save("b" * 16, ROWS)
        self.assertEqual(saved_scene.snapshot(self.root)["status"], "ambiguous")

    def test_conflicting_tips_fail_closed(self):
        first = self.library.save(ENV, ROWS)
        other = self.library.save(ENV, ROWS[:1], parent=first)
        self.library.save(ENV, ROWS[1:], parent=first)
        self.assertIn(other, self.library.export())
        self.assertEqual(saved_scene.snapshot(self.root)["status"], "ambiguous")

    def test_invalid_archive_prevents_fallback(self):
        bench_store(self.root).save(ROWS)
        (self.root / (self.library.prefix + "f" * 64 + ".z")).write_bytes(b"bad")
        result = saved_scene.snapshot(self.root)
        self.assertEqual(result["status"], "unavailable")
        self.assertIsNone(result["scene"])

    def test_explicit_refresh_uses_configured_replica_and_keeps_local_on_failure(self):
        self.library.save(ENV, ROWS[:1])

        class Replica:
            def __init__(self, *, fails=False):
                self.fails = fails
                self.calls = 0

            def pull(self):
                self.calls += 1
                if self.fails:
                    raise RuntimeError("offline")
                first = next(iter(self.library.heads().values()))[0]
                self.library.save(ENV, ROWS, parent=first)

        # The mock never opens a network connection or publishes a version.
        ready = Replica()
        ready.library = self.library
        with patch.object(saved_scene.Replica, "configured", return_value=ready):
            result = saved_scene.snapshot(self.root, refresh=True)
        self.assertEqual(ready.calls, 1)
        self.assertEqual(result["sync"], "current")
        self.assertEqual(result["scene"]["points"], ROWS)

        offline = Replica(fails=True)
        offline.library = self.library
        with patch.object(saved_scene.Replica, "configured", return_value=offline):
            result = saved_scene.snapshot(self.root, refresh=True)
        self.assertEqual(offline.calls, 1)
        self.assertEqual(result["sync"], "offline")
        self.assertEqual(result["scene"]["points"], ROWS)

    def test_missing_storage_and_busy_lock_return_no_geometry(self):
        self.assertEqual(saved_scene.snapshot(self.root / "missing")["status"], "unavailable")
        with locked(self.root, wait=False):
            result = saved_scene.snapshot(self.root)
        self.assertEqual(result, dict(status="unavailable", scene=None, sync="busy"))


if __name__ == "__main__":
    unittest.main()
