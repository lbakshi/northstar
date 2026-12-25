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
