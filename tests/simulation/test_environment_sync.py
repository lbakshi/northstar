"""Synthetic local Git exchange; every real GitHub privacy check is mocked."""

import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from adapters.skydive import environment_sync as transport
from adapters.skydive.environment_library import EnvironmentLibrary


IDENTITY = {"workspace": "synthetic-bench", "device_id": "synthetic-arm",
            "calibration": "synthetic-calibration", "frame": "nominal_arm_base_mm"}
ENVIRONMENT = "0123456789abcdef"
ROWS_A = [[1, 2, 3, 10, 20, 30, 1_700_000_000_000]]
ROWS_B = [[4, 5, 6, 40, 50, 60, 1_700_000_000_100]]
ROWS_C = [[7, 8, 9, 70, 80, 90, 1_700_000_000_200]]


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                          check=True).stdout.strip()


class EnvironmentSyncTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bare = self.root / "private-synthetic.git"
        git(self.root, "init", "--bare", "--initial-branch=main", str(self.bare))
        self.first = self.root / "first"
        git(self.root, "clone", str(self.bare), str(self.first))
        git(self.first, "config", "user.name", "Synthetic Test")
        git(self.first, "config", "user.email", "synthetic@example.test")
        (self.first / "README.md").write_text("synthetic private transport\n")
        git(self.first, "add", "README.md")
        git(self.first, "commit", "-m", "Synthetic seed")
        git(self.first, "push", "origin", "main")
        self.second = self.root / "second"
        git(self.root, "clone", str(self.bare), str(self.second))
        git(self.second, "config", "user.name", "Synthetic Test")
        git(self.second, "config", "user.email", "synthetic@example.test")
        self.lib_a = self.library("a")
        self.lib_b = self.library("b")
        # Local bare paths exist only inside this test; production sync always
        # uses _privacy to verify the effective GitHub origin via gh api.

    def sync(self, library, checkout):
        with patch.object(transport, "_privacy",
                          side_effect=lambda _: (str(self.bare), "main")):
            return transport.sync(library, checkout)

    def library(self, name):
        root = self.root / name
        root.mkdir()
        return EnvironmentLibrary(root, IDENTITY)

    def test_two_independent_checkouts_exchange_only_version_archives(self):
        first_version = self.lib_a.save(ENVIRONMENT, ROWS_A)
        self.assertEqual(self.sync(self.lib_a, self.first),
                         {"imported": 0, "exported": 1})
        self.assertEqual(self.sync(self.lib_b, self.second),
                         {"imported": 1, "exported": 0})
        self.assertEqual(self.lib_b.heads()[ENVIRONMENT], (first_version, ROWS_A))
        self.assertEqual(git(self.first, "ls-files"),
                         "README.md\n" + transport._scope(self.lib_a) + "/" + first_version + ".z")
        self.assertEqual(git(self.second, "status", "--porcelain"), "")

    def test_offline_divergent_versions_survive_merge_without_force(self):
        base = self.lib_a.save(ENVIRONMENT, ROWS_A)
        self.sync(self.lib_a, self.first)
        self.sync(self.lib_b, self.second)
        left = self.lib_a.save(ENVIRONMENT, ROWS_B, parent=base)
        right = self.lib_b.save(ENVIRONMENT, ROWS_C, parent=base)
        # Simulate a previous offline sync committed locally in checkout two.
        folder = self.second / transport._scope(self.lib_b)
        (folder / (right + ".z")).write_bytes(self.lib_b.export()[right])
        git(self.second, "add", "--", str((folder / (right + ".z")).relative_to(self.second)))
        git(self.second, "commit", "-m", "Synthetic offline version")
        self.sync(self.lib_a, self.first)
        result = self.sync(self.lib_b, self.second)
        self.assertEqual(result["exported"], 1)
        self.assertEqual(self.lib_b.conflicts(), {ENVIRONMENT})
        self.assertEqual(set(self.lib_b.export()), {base, left, right})
        git(self.first, "pull", "--ff-only")
        self.assertEqual(set(transport._files(self.first, transport._scope(self.lib_a))),
                         {base, left, right})

    def test_unrelated_local_edit_is_never_published(self):
        self.lib_a.save(ENVIRONMENT, ROWS_A)
        (self.first / "private-notes.txt").write_text("not an archive")
        before = git(self.bare, "rev-parse", "main")
        with self.assertRaisesRegex(ValueError, "local edits"):
            self.sync(self.lib_a, self.first)
        self.assertEqual(git(self.bare, "rev-parse", "main"), before)

    def test_unrelated_local_commit_is_never_published(self):
        self.lib_a.save(ENVIRONMENT, ROWS_A)
        (self.first / "private-notes.txt").write_text("not an archive")
        git(self.first, "add", "private-notes.txt")
        git(self.first, "commit", "-m", "Synthetic unrelated commit")
        before = git(self.bare, "rev-parse", "main")
        with self.assertRaisesRegex(ValueError, "Unrelated or mutable"):
            self.sync(self.lib_a, self.first)
        self.assertEqual(git(self.bare, "rev-parse", "main"), before)

    def test_target_change_after_local_commit_prevents_push(self):
        self.lib_a.save(ENVIRONMENT, ROWS_A)
        before = git(self.bare, "rev-parse", "main")
        with patch.object(transport, "_privacy", side_effect=[
                (str(self.bare), "main"), ("https://github.com/other/private.git", "main")]):
            with self.assertRaisesRegex(ValueError, "target changed"):
                transport.sync(self.lib_a, self.first)
        self.assertEqual(git(self.bare, "rev-parse", "main"), before)

    def test_reverted_unrelated_file_does_not_cross_in_history(self):
        before = git(self.bare, "rev-parse", "main")
        (self.first / "notes").write_text("unrelated")
        git(self.first, "add", "notes")
        git(self.first, "commit", "-m", "Unrelated")
        git(self.first, "revert", "--no-edit", "HEAD")
        self.lib_a.save(ENVIRONMENT, ROWS_A)
        with self.assertRaisesRegex(ValueError, "Unrelated or mutable"):
            self.sync(self.lib_a, self.first)
        self.assertEqual(git(self.bare, "rev-parse", "main"), before)

    def test_public_and_wrong_github_target_fail_closed_before_transfer(self):
        def check(origin, info=None):
            with patch.object(transport, "_git", side_effect=lambda _path, *args: origin):
                with patch.object(transport, "_run", return_value=json.dumps(info or {})) as api:
                    with self.assertRaises(ValueError):
                        transport._privacy(self.first)
                    if "lbakshi/northstar" in origin:
                        api.assert_not_called()

        check("https://github.com/lbakshi/northstar.git")
        check("https://github.com/example/private-scans.git", {
            "full_name": "example/private-scans", "private": False,
            "visibility": "public", "default_branch": "main"})
        check("https://github.com/example/private-scans.git", {
            "full_name": "example/different", "private": True,
            "visibility": "private", "default_branch": "main"})
        check(str(self.bare))

    def test_private_gate_checks_effective_fetch_push_urls_and_gh_identity(self):
        url = "git@github.com:example/private-scans.git"
        info = {"full_name": "example/private-scans", "private": True,
                "visibility": "private", "default_branch": "main"}
        with patch.object(transport, "_git", return_value=url) as git_lookup:
            with patch.object(transport, "_run", return_value=json.dumps(info)) as api:
                self.assertEqual(transport._privacy(self.first), (url, "main"))
                self.assertEqual(git_lookup.call_count, 2)
                self.assertEqual(api.call_args.args[0],
                                 ["gh", "api", "--hostname", "github.com", "repos/example/private-scans"])
        with patch.object(transport, "_git", side_effect=[url, "another-target"]):
            with patch.object(transport, "_run") as api:
                with self.assertRaisesRegex(ValueError, "push target"):
                    transport._privacy(self.first)
                api.assert_not_called()


if __name__ == "__main__":
    unittest.main()
