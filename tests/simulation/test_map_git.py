"""Synthetic, local bare-repository checks for encrypted map transport."""

import base64
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from adapters.skydive.map_git import MapGit, PREFIX


def git(*args, cwd=None, input=None):
    return subprocess.run(("git", *map(str, args)), cwd=cwd, input=input,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout


def token(marker: int) -> bytes:
    # Structurally Fernet-shaped, deliberately unauthenticated synthetic bytes.
    return base64.urlsafe_b64encode(bytes([128]) + bytes(8) + bytes(16)
                                    + bytes([marker]) * 16 + bytes(32))


class MapGitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.origin = self.root / "origin.git"
        git("init", "--bare", "-q", self.origin)
        seed = self.root / "seed"
        git("init", "-q", seed)
        git("-C", seed, "config", "user.name", "Synthetic")
        git("-C", seed, "config", "user.email", "synthetic@example.invalid")
        (seed / "README.md").write_text("source stays intact\n")
        git("-C", seed, "add", "README.md")
        git("-C", seed, "commit", "-qm", "Seed")
        git("-C", seed, "push", "-q", self.origin, "HEAD:refs/heads/main")
        self.pinned = patch("adapters.skydive.map_git.ORIGIN", str(self.origin))
        self.pinned.start()
        self.addCleanup(self.pinned.stop)
        self.name = "a" * 64 + "/" + "b" * 64 + ".fernet"

    def test_fetch_add_noop_and_source_preserved(self):
        client = MapGit(self.root / "app")
        self.assertEqual(client.fetch(), {})
        before = git("--git-dir", self.origin, "rev-parse", "main")
        client.add({})
        self.assertEqual(git("--git-dir", self.origin, "rev-parse", "main"), before)
        client.add({self.name: token(1), "library.fernet": token(2)})
        other = MapGit(self.root / "second-app")
        self.assertEqual(other.fetch(), {self.name: token(1), "library.fernet": token(2)})
        self.assertEqual(git("--git-dir", self.origin, "show", "main:README.md"),
                         b"source stays intact\n")
        self.assertFalse((client.root / "README.md").exists())
        with self.assertRaises(ValueError):
            client.add({self.name: token(1)})

    def test_rejects_invalid_names_and_tokens_before_push(self):
        client = MapGit(self.root / "app")
        client.fetch()
        before = git("--git-dir", self.origin, "rev-parse", "main")
        for files in ({"../escape.fernet": token(1)},
                      {"library.fernet": b"plaintext"},
                      {"library.fernet": token(1) + b"\n"},
                      {"library.fernet": b"g" * 1_400_001},
                      {"library.fernet": "not bytes"}):
            with self.subTest(files=tuple(files)):
                with self.assertRaises(ValueError):
                    client.add(files)
        self.assertEqual(git("--git-dir", self.origin, "rev-parse", "main"), before)

    def test_race_fails_then_refetch_reconciles(self):
        first = MapGit(self.root / "first")
        second = MapGit(self.root / "second")
        first.fetch()
        second.fetch()
        first.add({self.name: token(1)})
        with self.assertRaises(RuntimeError):
            second.add({"library.fernet": token(2)})
        self.assertEqual(second.fetch(), {self.name: token(1)})
        second.add({"library.fernet": token(2)})
        self.assertEqual(first.fetch(), {self.name: token(1), "library.fernet": token(2)})

    def test_invalid_remote_tree_fails_closed(self):
        seed = self.root / "bad"
        git("clone", "-q", "-b", "main", self.origin, seed)
        git("-C", seed, "config", "user.name", "Synthetic")
        git("-C", seed, "config", "user.email", "synthetic@example.invalid")
        target = seed / PREFIX / "library.fernet"
        target.parent.mkdir(parents=True)
        target.symlink_to("README.md")
        git("-C", seed, "add", ".")
        git("-C", seed, "commit", "-qm", "Bad map tree")
        git("-C", seed, "push", "-q", self.origin, "HEAD:main")
        with self.assertRaises(RuntimeError):
            MapGit(self.root / "app").fetch()

    def test_refuses_symlinked_cache_and_inherited_git_directory(self):
        outside = self.root / "outside"
        outside.mkdir()
        link = self.root / "linked-app"
        link.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(RuntimeError):
            MapGit(link).fetch()
        app = self.root / "app"
        app.mkdir()
        (app / "map-git.git").symlink_to(outside, target_is_directory=True)
        with self.assertRaises(RuntimeError):
            MapGit(app).fetch()
        (app / "map-git.git").unlink()
        with patch.dict("os.environ", {"GIT_DIR": str(outside),
                                      "GIT_INDEX_FILE": str(self.root / "wrong-index")}):
            self.assertEqual(MapGit(app).fetch(), {})
        self.assertFalse((self.root / "wrong-index").exists())


if __name__ == "__main__":
    unittest.main()
