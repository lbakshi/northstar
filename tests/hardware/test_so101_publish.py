"""Two local clones and a bare remote. No network, credentials or serial devices."""

import os
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from adapters.hardware import so101_publish as pub


def pair(label):
    return {name: f'<a id="physical-{label}"></a>\n\n### {label} in {name}\n\nTest finding.'
            for name in (pub.LEDGER, pub.PLAYBOOK)}


class LocalGit(TestCase):
    def setUp(self):
        self.assertEqual(pub.BRANCH, "main")
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, {
            "HOME": str(self.base), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_ALLOW_PROTOCOL": "file",
        }))
        self.origin = self.base / "shared.git"
        self.first = self.base / "first"
        self.second = self.base / "second"
        self.enterContext(patch.object(pub, "DESTINATIONS", {str(self.origin)}))
        pub.git(self.base, "init", "--bare", "-b", "main", str(self.origin))
        pub.git(self.base, "clone", str(self.origin), str(self.first))
        for file, content in ((pub.LEDGER, "# Ledger\n"),
                              (pub.PLAYBOOK, f"# Playbook\n\n{pub.SECTION}\n\n## Later\n\nPreserve me.\n"),
                              ("private.txt", "Unrelated\n")):
            path = self.first / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        self.configure(self.first)
        pub.git(self.first, "add", "--", pub.LEDGER, pub.PLAYBOOK, "private.txt")
        pub.git(self.first, "commit", "-m", "Initialize shared documents")
        pub.git(self.first, "push", "-u", "origin", "main")
        pub.git(self.base, "clone", str(self.origin), str(self.second))
        self.configure(self.second)

    def configure(self, root):
        pub.git(root, "config", "user.name", "Offline Tester")
        pub.git(root, "config", "user.email", "test@example.invalid")

    def remote(self, filename):
        return pub.git(self.origin, "show", "HEAD:" + filename)


class PublishTests(LocalGit):
    def test_two_macs_preserve_both_lessons_and_retry_without_duplicates(self):
        result = pub.publish(self.first, [pair("one")])
        self.assertTrue(result["checkout_current"])
        self.assertEqual(result["commit"], pub.git(self.origin, "rev-parse", "HEAD"))
        second = pub.publish(self.second, [pair("two")])
        replay = pub.publish(self.first, [pair("one"), pair("two")])
        self.assertEqual(second, replay)
        self.assertEqual(pub.git(self.origin, "rev-list", "--count", "HEAD"), "3")
        self.assertEqual(pub.git(self.origin, "symbolic-ref", "HEAD"), "refs/heads/main")
        self.assertEqual(pub.git(self.origin, "for-each-ref", "--format=%(refname)",
                                 "refs/heads"), "refs/heads/main")
        for filename in (pub.LEDGER, pub.PLAYBOOK):
            content = self.remote(filename)
            self.assertEqual(content.count(pair("one")[filename]), 1)
            self.assertEqual(content.count(pair("two")[filename]), 1)
            self.assertEqual((self.first / filename).read_text().strip(), content)
        self.assertTrue(self.remote(pub.PLAYBOOK).endswith("## Later\n\nPreserve me."))

    def test_unrelated_commit_index_and_worktree_stay_private(self):
        private = self.first / "private.txt"
        private.write_text("unsent commit")
        pub.git(self.first, "commit", "-am", "Keep local")
        private.write_text("unsent staged")
        pub.git(self.first, "add", "private.txt")
        (self.first / pub.LEDGER).write_text("a local draft")
        before = pub.git(self.first, "status", "--porcelain")
        result = pub.publish(self.first, [pair("new")])
        self.assertFalse(result["checkout_current"])
        self.assertEqual(pub.git(self.first, "status", "--porcelain"), before)
        self.assertEqual(pub.git(self.first, "show", ":private.txt"), "unsent staged")
        self.assertEqual((self.first / pub.LEDGER).read_text(), "a local draft")
        self.assertEqual(self.remote("private.txt"), "Unrelated")
        self.assertNotIn("draft", self.remote(pub.LEDGER))
        self.assertEqual(pub.git(self.origin, "rev-list", "--count", "HEAD"), "2")

    def test_refuses_retired_branch_wrong_upstream_and_substituted_push_url(self):
        pub.git(self.first, "checkout", "-b", "codex/so101-training")
        with self.assertRaises(pub.Pending):
            pub.publish(self.first, [pair("other")])
        pub.git(self.first, "checkout", "main")
        pub.git(self.first, "update-ref", "refs/remotes/origin/other",
                pub.git(self.first, "rev-parse", "HEAD"))
        pub.git(self.first, "branch", "--set-upstream-to=origin/other", "main")
        with self.assertRaises(pub.Pending):
            pub.publish(self.first, [pair("other")])
        pub.git(self.first, "branch", "--set-upstream-to=origin/main", "main")
        pub.git(self.first, "remote", "set-url", "--push", "origin", str(self.second))
        with self.assertRaises(pub.Pending):
            pub.publish(self.first, [pair("other")])
        self.assertEqual(pub.git(self.origin, "rev-list", "--count", "HEAD"), "1")
        self.assertEqual(pub.git(self.origin, "for-each-ref", "--format=%(refname)",
                                 "refs/heads"), "refs/heads/main")

    def test_concurrent_push_rejects_then_rebuilds_from_winner(self):
        original = pub.git
        raced = False

        def race(root, *args):
            nonlocal raced
            if args[0] == "push" and not raced:
                raced = True
                pub.publish(self.second, [pair("winner")])
            return original(root, *args)

        with patch.object(pub, "git", race), self.assertRaises(pub.Pending):
            pub.publish(self.first, [pair("loser")])
        self.assertTrue(raced)
        self.assertNotIn("loser", self.remote(pub.LEDGER))
        pub.publish(self.first, [pair("loser")])
        self.assertEqual(pub.git(self.origin, "rev-list", "--count", "HEAD"), "3")
        for name in (pub.LEDGER, pub.PLAYBOOK):
            self.assertIn(pair("winner")[name], self.remote(name))
            self.assertIn(pair("loser")[name], self.remote(name))

    def test_conflicting_or_one_sided_session_is_never_silently_accepted(self):
        pub.publish(self.first, [pair("one")])
        original = (self.first / pub.LEDGER).read_text()
        for change in ("", "different"):
            edited = original.replace(
                pair("one")[pub.LEDGER], change or '<a id="physical-one"></a>\n\nChanged')
            (self.first / pub.LEDGER).write_text(edited)
            pub.git(self.first, "commit", "-am", "Simulate a conflicting correction")
            pub.git(self.first, "push", "origin", pub.BRANCH)
            with self.assertRaises(pub.Pending):
                pub.publish(self.second, [pair("one")])
