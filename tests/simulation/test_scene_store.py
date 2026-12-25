"""Offline persistence and isolation checks using temporary scene directories."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from adapters.skydive.scene_store import SceneStore


ROWS = [[12.5, -3, 40, 255, 20, 0, 1_700_000_000_000]]


class SceneStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.store = SceneStore(self.root, workspace="bench", device_id="SO-101",
                                calibration="fingerprint-1")

    def test_separate_process_reads_private_historical_rows(self):
        self.store.save(ROWS)
        path = self.root / self.store.name
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(path.read_text())["status"], "historical_unverified")
        code = ("import json,sys; from pathlib import Path; "
                "from adapters.skydive.scene_store import SceneStore; "
                "print(json.dumps(SceneStore(Path(sys.argv[1]), workspace='bench', "
                "device_id='SO-101', calibration='fingerprint-1').load()))")
        result = subprocess.run([sys.executable, "-B", "-c", code, str(self.root)],
                                cwd=Path(__file__).resolve().parents[2],
                                capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout), ROWS)

    def test_identity_changes_are_isolated(self):
        self.store.save(ROWS)
        for identity in ({"workspace": "other", "device_id": "SO-101", "calibration": "fingerprint-1"},
                         {"workspace": "bench", "device_id": "other", "calibration": "fingerprint-1"},
                         {"workspace": "bench", "device_id": "SO-101", "calibration": "fingerprint-2"}):
            with self.subTest(identity=identity):
                other = SceneStore(self.root, **identity)
                self.assertEqual(other.load(), [])
                other.clear()
                self.assertEqual(self.store.load(), ROWS)

    def test_interrupted_save_preserves_previous_scene(self):
        self.store.save(ROWS)
        with patch("adapters.skydive.scene_store.os.replace", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                self.store.save([[1, 2, 3, 1, 2, 3, 1_700_000_000_010]])
        self.assertEqual(self.store.load(), ROWS)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), [self.store.name])

    def test_corruption_and_symlinks_do_not_load(self):
        path = self.root / self.store.name
        path.write_text("broken json")
        self.assertEqual(self.store.load(), [])
        path.write_text(json.dumps({"identity": self.store.identity,
                                    "status": "verified_clearance", "rows": ROWS}))
        self.assertEqual(self.store.load(), [])
        path.unlink()
        protected = self.root / "protected"
        protected.write_text("private")
        path.symlink_to(protected)
        self.assertEqual(self.store.load(), [])
        self.store.save(ROWS)
        self.assertEqual(protected.read_text(), "private")
        self.assertEqual(self.store.load(), ROWS)

    def test_clear_is_durable_and_scoped(self):
        self.store.save(ROWS)
        self.store.clear()
        reopened = SceneStore(self.root, workspace="bench", device_id="SO-101",
                              calibration="fingerprint-1")
        self.assertEqual(reopened.load(), [])
        self.assertEqual(json.loads((self.root / self.store.name).read_text())["rows"], [])
        self.assertEqual((self.root / self.store.name).stat().st_mode & 0o777, 0o600)

    def test_rejects_images_bad_rows_and_symlink_root(self):
        for rows in ([ROWS[0] + ["image"]], [[0, 0, 0, 0, 0, 0, True]],
                     [[float("nan"), 0, 0, 0, 0, 0, 1_700_000_000_000]],
                     ROWS * 4097):
            with self.subTest(length=len(rows)):
                with self.assertRaises(ValueError):
                    self.store.save(rows)
        link = self.root / "link"
        link.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            SceneStore(link, workspace="bench", device_id="SO-101",
                       calibration="fingerprint-1").save(ROWS)


if __name__ == "__main__":
    unittest.main()
