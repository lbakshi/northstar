"""Synthetic private tip persistence, with no images, device or network."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from adapters.skydive.scene_store import SceneStore


TIP = {"xyz_mm": [100., 22., 175.], "capture_ms": 1_700_000_000_200,
       "views": 5, "sensitivity_mm": 20, "max_error_px": 1.25,
       "signature": "b" * 64, "map_ms": 1_700_000_000_100,
       "anchors": [f"{i:032x}" for i in range(8)]}


class TipStoreTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = SceneStore(self.root, workspace="bench", device_id="SO-101",
                                calibration="fingerprint-1")

    def test_private_roundtrip_and_identity_isolation(self):
        self.store.save_tip(TIP)
        path = self.root / self.store.tip_name
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.store.load_tip(), TIP)
        self.assertEqual(set(json.loads(path.read_text())), {"identity", "status", "tip"})
        for change in ({"workspace": "elsewhere"}, {"device_id": "other"},
                       {"calibration": "new"}):
            with self.subTest(change=change):
                identity = dict(workspace="bench", device_id="SO-101",
                                calibration="fingerprint-1")
                identity.update(change)
                other = SceneStore(self.root, **identity)
                self.assertIsNone(other.load_tip())
                other.clear()
                self.assertEqual(self.store.load_tip(), TIP)

    def test_interrupted_save_keeps_previous_record(self):
        self.store.save_tip(TIP)
        with patch("adapters.skydive.scene_store.os.replace", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                self.store.save_tip(dict(TIP, xyz_mm=[110., 22., 175.]))
        self.assertEqual(self.store.load_tip(), TIP)
        self.assertEqual([p.name for p in self.root.iterdir()], [self.store.tip_name])

    def test_clear_tip_and_clear_map_are_durable(self):
        row = [[1, 2, 3, 1, 2, 3, TIP["map_ms"]]]
        self.store.save(row)
        self.store.save_tip(TIP)
        self.store.clear_tip()
        self.assertIsNone(self.store.load_tip())
        self.assertEqual(self.store.load(), row)
        self.store.save_tip(TIP)
        self.store.clear()
        reopened = SceneStore(self.root, workspace="bench", device_id="SO-101",
                              calibration="fingerprint-1")
        self.assertIsNone(reopened.load_tip())
        self.assertEqual(reopened.load(), [])

    def test_invalid_fields_and_symlinks_are_rejected(self):
        for changes in ({"xyz_mm": [float("nan"), 0, 0]},
                        {"xyz_mm": [True, 0, 0]}, {"capture_ms": True},
                        {"views": 9}, {"sensitivity_mm": 0}, {"max_error_px": float("inf")},
                        {"signature": "z" * 64}, {"map_ms": TIP["capture_ms"] + 1},
                        {"anchors": TIP["anchors"][:7]},
                        {"anchors": TIP["anchors"][:7] + TIP["anchors"][:1]},
                        {"jpeg": "private bytes"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.store.save_tip(dict(TIP, **changes))
        path = self.root / self.store.tip_name
        protected = self.root / "protected"
        protected.write_text("private")
        path.symlink_to(protected)
        self.assertIsNone(self.store.load_tip())
        self.store.save_tip(TIP)
        self.assertEqual(protected.read_text(), "private")
        self.assertEqual(self.store.load_tip(), TIP)
        link = self.root / "link"
        link.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            SceneStore(link, workspace="bench", device_id="SO-101",
                       calibration="fingerprint-1").save_tip(TIP)

    def test_malformed_and_publicly_readable_records_are_ignored(self):
        self.store.save_tip(TIP)
        path = self.root / self.store.tip_name
        data = json.loads(path.read_text())
        for changes in ({"status": "verified_clearance"},
                        {"identity": dict(self.store.identity, workspace="other")},
                        {"tip": dict(TIP, image="raw")},
                        {"extra": True}):
            with self.subTest(changes=changes):
                path.write_text(json.dumps(dict(data, **changes)))
                self.assertIsNone(self.store.load_tip())
        path.write_text(json.dumps(data))
        path.chmod(0o644)
        self.assertIsNone(self.store.load_tip())

    def test_private_anchor_signatures_are_bounded_and_aligned(self):
        for features in ([], ["bad"]*8, [None]*9, "a"*8, [True]*8):
            with self.assertRaises(ValueError):
                self.store.save_tip(dict(TIP, features=features))
        tip = dict(TIP, anchors=[f"{i:032x}" for i in range(32)], features=["b"*64]*32)
        self.store.save_tip(tip)
        self.assertEqual(self.store.load_tip(), tip)
        self.store.clear()
        self.assertIsNone(self.store.load_tip())


if __name__ == "__main__":
    unittest.main()
