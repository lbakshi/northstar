"""Offline replica exchange for private, historical scene versions."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zlib

from adapters.skydive.environment_library import EnvironmentLibrary
from adapters.skydive.scene_store import SceneStore


ENV = "a" * 16
ROWS = [[1, 2, 3, 255, 0, 0, 1_700_000_000_000]]
SURFACE = {
    "vertices": [[0, 0, 100, 255, 0, 0, ROWS[0][6]],
                 [20, 0, 100, 0, 255, 0, ROWS[0][6]],
                 [0, 20, 100, 0, 0, 255, ROWS[0][6]]],
    "triangles": [[0, 1, 2]],
}


class EnvironmentLibraryTests(unittest.TestCase):
    def setUp(self):
        self.left_dir = TemporaryDirectory()
        self.right_dir = TemporaryDirectory()
        self.addCleanup(self.left_dir.cleanup)
        self.addCleanup(self.right_dir.cleanup)
        identity = SceneStore(Path(self.left_dir.name), workspace="bench", device_id="SO-101",
                              calibration="cal-1").identity
        self.left = EnvironmentLibrary(Path(self.left_dir.name), identity)
        self.right = EnvironmentLibrary(Path(self.right_dir.name), identity)

    def transfer(self, source, target):
        for version, data in source.export().items():
            target.ingest(version, data)

    def test_replica_history_and_private_immutable_files(self):
        first = self.left.save(ENV, ROWS)
        second = self.left.save(ENV, [[4, 5, 6, 0, 255, 0, ROWS[0][6]]], parent=first)
        self.transfer(self.left, self.right)
        self.assertEqual(self.right.heads()[ENV][0], second)
        self.assertEqual(self.right.conflicts(), set())
        self.assertEqual(set(self.right.export()), {first, second})
        self.assertTrue(all((p.stat().st_mode & 0o777) == 0o600
                            for p in Path(self.right_dir.name).glob("environment-*.z")))
        self.assertEqual(self.left.export()[first], self.right.export()[first])
        self.assertTrue(self.left.prefix.startswith("environment-" + self.left.scope[:32] + "-"))
        archive = zlib.decompress(self.left.export()[first])
        self.assertNotIn(b"bench", archive)
        self.assertNotIn(b"SO-101", archive)
        self.assertNotIn(b"cal-1", archive)

    def test_surface_version_round_trip_and_legacy_bytes(self):
        legacy = self.left.save(ENV, ROWS)
        legacy_value = json.loads(zlib.decompress(self.left.export()[legacy]))
        self.assertEqual(legacy_value["schema"], "environment-v1")
        self.assertEqual(set(legacy_value),
                         {"scope", "schema", "frame", "env_id", "parents", "rows", "status", "clear"})
        self.assertIsNone(self.left.surface(legacy))
        covered = self.left.save(ENV, ROWS, parent=legacy, surface=SURFACE)
        self.assertNotEqual(covered, legacy)
        self.transfer(self.left, self.right)
        self.assertEqual(self.right.heads()[ENV], (covered, ROWS))
        self.assertEqual(self.right.surface(covered), SURFACE)
        self.assertIsNone(self.right.surface(legacy))
        self.assertEqual(json.loads(zlib.decompress(self.right.export()[covered]))["schema"],
                         "environment-v2")

    def test_clear_retains_history_without_active_surface(self):
        version = self.left.save(ENV, ROWS, surface=SURFACE)
        self.left.clear()
        cleared, rows = self.left.heads()[ENV]
        self.assertEqual(rows, [])
        self.assertIsNone(self.left.surface(cleared))
        self.transfer(self.left, self.right)
        self.assertEqual(self.right.heads()[ENV], (cleared, []))
        self.assertEqual(self.right.surface(version), SURFACE)

    def test_invalid_surface_is_rejected_at_write_and_import(self):
        cases = [
            {"vertices": SURFACE["vertices"], "triangles": SURFACE["triangles"], "image": "x"},
            {"vertices": SURFACE["vertices"][:2], "triangles": SURFACE["triangles"]},
            {"vertices": SURFACE["vertices"], "triangles": []},
            {"vertices": SURFACE["vertices"], "triangles": [[0, 1, 3]]},
            {"vertices": SURFACE["vertices"], "triangles": [[0, 1, 1]]},
            {"vertices": SURFACE["vertices"], "triangles": [[0, 1, 2], [2, 0, 1]]},
            {"vertices": [[True, *v[1:]] for v in SURFACE["vertices"]],
             "triangles": SURFACE["triangles"]},
            {"vertices": [[3001, *v[1:]] for v in SURFACE["vertices"]],
             "triangles": SURFACE["triangles"]},
            {"vertices": [[*v[:3], 256, *v[4:]] for v in SURFACE["vertices"]],
             "triangles": SURFACE["triangles"]},
            {"vertices": [[*v[:6], 100] for v in SURFACE["vertices"]],
             "triangles": SURFACE["triangles"]},
            {"vertices": [*SURFACE["vertices"][:2],
                          [40, 0, 100, 0, 0, 255, ROWS[0][6]]],
             "triangles": SURFACE["triangles"]},
            {"vertices": [*SURFACE["vertices"][:2],
                          [*SURFACE["vertices"][2][:6], ROWS[0][6] + 1]],
             "triangles": SURFACE["triangles"]},
        ]
        for index, surface in enumerate(cases):
            with self.subTest(index=index):
                with self.assertRaises(ValueError):
                    self.left.save(ENV, ROWS, surface=surface)
                value = {"scope": self.left.scope, "schema": "environment-v2",
                         "frame": "nominal_arm_base_mm", "env_id": ENV,
                         "parents": [], "rows": ROWS, "status": "historical_unverified",
                         "clear": False, "surface": surface}
                raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
                with self.assertRaises(ValueError):
                    self.right.ingest(hashlib.sha256(raw).hexdigest(), zlib.compress(raw))
        with self.assertRaises(ValueError):
            self.left.save(ENV, [], surface=SURFACE)
        with self.assertRaises(ValueError):
            self.left.surface("0" * 64)

    def test_surface_requires_active_rows_in_imported_version(self):
        value = {"scope": self.left.scope, "schema": "environment-v2",
                 "frame": "nominal_arm_base_mm", "env_id": ENV,
                 "parents": [], "rows": [], "status": "historical_unverified",
                 "clear": False, "surface": SURFACE}
        for clear in (False, True):
            with self.subTest(clear=clear):
                value["clear"] = clear
                raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
                with self.assertRaises(ValueError):
                    self.right.ingest(hashlib.sha256(raw).hexdigest(), zlib.compress(raw))
        value["rows"] = ROWS
        value["schema"] = "environment-v1"
        value["clear"] = False
        raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
        with self.assertRaises(ValueError):
            self.right.ingest(hashlib.sha256(raw).hexdigest(), zlib.compress(raw))
        self.assertEqual(self.right.export(), {})

    def test_divergent_heads_survive_exchange(self):
        first = self.left.save(ENV, ROWS)
        self.transfer(self.left, self.right)
        left_tip = self.left.save(ENV, [[2, 2, 3, 255, 0, 0, ROWS[0][6]]], parent=first)
        right_tip = self.right.save(ENV, [[3, 2, 3, 255, 0, 0, ROWS[0][6]]], parent=first)
        self.transfer(self.left, self.right)
        self.transfer(self.right, self.left)
        for replica in (self.left, self.right):
            self.assertNotIn(ENV, replica.heads())
            self.assertEqual(replica.conflicts(), {ENV})
            self.assertTrue({left_tip, right_tip} <= set(replica.export()))

    def test_clear_remains_empty_after_replay_of_old_versions(self):
        first = self.left.save(ENV, ROWS)
        old = self.left.export()
        self.left.clear()
        clear_tip, rows = self.left.heads()[ENV]
        self.assertEqual(rows, [])
        self.transfer(self.left, self.right)
        self.assertEqual(self.right.heads()[ENV], (clear_tip, []))
        for version, data in old.items():
            self.right.ingest(version, data)
        self.assertEqual(self.right.heads()[ENV], (clear_tip, []))
        self.assertNotEqual(first, clear_tip)
        renewed = self.right.save(ENV, ROWS, parent=clear_tip)
        self.assertEqual(self.right.heads()[ENV], (renewed, ROWS))

    def test_identity_and_payload_validation(self):
        version = self.left.save(ENV, ROWS)
        data = self.left.export()[version]
        different = EnvironmentLibrary(Path(self.right_dir.name),
                                       SceneStore(Path(self.right_dir.name), workspace="other",
                                                  device_id="SO-101", calibration="cal-1").identity)
        with self.assertRaises(ValueError):
            different.ingest(version, data)
        for bad_version, bad_data in (("../escape", data), (version, b"bad"),
                                      ("b" * 64, data), (version, data + b"extra"),
                                      (version, data[:4])):
            with self.subTest(bad_version=bad_version):
                with self.assertRaises(ValueError):
                    self.right.ingest(bad_version, bad_data)
        with self.assertRaises(ValueError):
            self.left.save("../escape", ROWS)
        with self.assertRaises(ValueError):
            self.left.save(ENV, ROWS, parent="b" * 64)
        with self.assertRaises(ValueError):
            self.left.save(ENV, [[float("nan"), 0, 0, 0, 0, 0, ROWS[0][6]]])
        canonical = zlib.decompress(data)
        noncanonical = canonical.replace(b'"clear":false', b'"clear":false,"clear":false')
        with self.assertRaises(ValueError):
            self.right.ingest(hashlib.sha256(noncanonical).hexdigest(), zlib.compress(noncanonical))
        self.assertEqual(self.right.export(), {})


if __name__ == "__main__":
    unittest.main()
