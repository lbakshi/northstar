"""Fernet round trips through a temporary bare origin. No GitHub or hardware."""

import base64
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from adapters.skydive import environment_agent as agent, encrypted_maps as maps, map_git
from tests.simulation import test_environment_sync as fixtures
from tests.simulation.test_environment_library import SURFACE


class EncryptedSync(unittest.TestCase):
    def setUp(self):
        self.git = fixtures.git
        self.data = fixtures.EnvironmentSyncTests()
        self.data.setUp()
        self.addCleanup(self.data.doCleanups)
        self.a, self.b = self.data.lib_a.root, self.data.lib_b.root
        self.remote = self.data.bare
        self.enterContext(patch.object(map_git, "ORIGIN", str(self.remote)))
        self.key = maps.create_key(self.a)
        shutil.copy(self.key, self.b / maps.KEY_FILE)
        self.env = fixtures.ENVIRONMENT

    def head(self):
        return self.git(self.remote, "rev-parse", "main")

    def seed(self):
        replica = agent.configure_encrypted(self.a)
        version = replica.library.save(self.env, fixtures.ROWS_A)
        self.assertEqual(agent.idle(self.a), "current")
        return version

    def test_only_authenticated_ciphertext_in_public_tree_and_no_duplicate_retry(self):
        before = self.head()
        version = self.seed()
        head = self.head()
        changed = self.git(self.remote, "diff", "--name-only", before, head).splitlines()
        self.assertEqual(len(changed), 2)
        self.assertTrue(all(p.startswith(map_git.PREFIX) and p.endswith(".fernet") for p in changed))
        replica = agent.Replica.configured(self.a)
        wire = map_git.MapGit(self.b).fetch()
        self.assertEqual(set(wire), {maps.MARKER, replica._path(version)})
        public = repr(wire).encode()
        for value in (version.encode(), self.env.encode(), replica.library.scope.encode(),
                      replica.library.export()[version], self.key.read_bytes(),
                      base64.urlsafe_b64encode(self.key.read_bytes()[:32]), b"historical_unverified"):
            self.assertNotIn(value, public)
        self.assertNotIn(self.key.read_bytes(), (self.a / agent.CONFIG).read_bytes())
        self.assertEqual(self.git(self.data.first, "status", "--porcelain"), "")
        self.assertEqual(self.git(self.data.first, "rev-parse", "HEAD"), before)
        # A lost local receipt after a successful push must not republish.
        replica.ack.unlink()
        self.assertEqual(agent.idle(self.a), "current")
        self.assertEqual(self.head(), head)
        remote = agent.configure_encrypted(self.b)
        self.assertEqual(remote.library.heads()[self.env], (version, fixtures.ROWS_A))
        self.assertFalse(remote.pending())
        self.assertEqual(self.head(), head)

    def test_surface_round_trip_remains_encrypted_and_clears(self):
        origin = self.head()
        writer = agent.configure_encrypted(self.a)
        version = writer.library.save(self.env, fixtures.ROWS_A, surface=SURFACE)
        self.assertEqual(agent.idle(self.a), "current")
        self.assertNotEqual(self.head(), origin)
        encrypted = map_git.MapGit(self.b).fetch()
        self.assertEqual(set(encrypted), {maps.MARKER, writer._path(version)})
        public = repr(encrypted).encode()
        self.assertNotIn(repr(SURFACE).encode(), public)
        self.assertNotIn(writer.library.export()[version], public)
        reader = agent.configure_encrypted(self.b)
        self.assertEqual(reader.library.heads()[self.env], (version, fixtures.ROWS_A))
        self.assertEqual(reader.library.surface(version), SURFACE)
        with agent.around_task(self.a):
            writer.library.clear()
        self.assertEqual(agent.idle(self.a), "current")
        with agent.around_task(self.b):
            cleared, rows = reader.library.heads()[self.env]
            self.assertEqual(rows, [])
            self.assertIsNone(reader.library.surface(cleared))

    def test_offline_changes_survive_process_restart_and_concurrent_edits(self):
        base = self.seed()
        b = agent.configure_encrypted(self.b)
        with patch.object(map_git.MapGit, "fetch", side_effect=RuntimeError("offline")):
            with agent.around_task(self.b):
                right = b.library.save(self.env, fixtures.ROWS_B, parent=base)
            self.assertEqual(agent.idle(self.b), "pending")
            self.assertTrue(b.pending())
        with agent.around_task(self.a):
            left = agent.library_at(self.a).save(self.env, fixtures.ROWS_C, parent=base)
        self.assertEqual(agent.idle(self.a), "current")
        code = """from pathlib import Path
from unittest.mock import patch
import sys
from adapters.skydive import environment_agent as agent, map_git
with patch.object(map_git, 'ORIGIN', sys.argv[1]):
    assert agent.idle(Path(sys.argv[2])) == 'conflict'
"""
        subprocess.run([sys.executable, "-B", "-c", code, str(self.remote), str(self.b)],
                       check=True, cwd=Path(__file__).resolve().parents[2])
        with agent.around_task(self.a):
            a = agent.library_at(self.a)
            self.assertEqual(set(a.export()), {base, left, right})
            self.assertEqual(a.conflicts(), {self.env})
            self.assertFalse(a.heads())
            a.clear()
        self.assertEqual(agent.idle(self.a), "current")
        with agent.around_task(self.b):
            self.assertEqual(b.library.heads()[self.env][1], [])

    def test_wrong_key_never_imports_or_publishes_and_key_replacement_stops_idle(self):
        self.seed()
        tip = self.head()
        (self.b / maps.KEY_FILE).unlink()
        maps.create_key(self.b)
        with self.assertRaises(ValueError):
            agent.configure_encrypted(self.b)
        self.assertFalse(agent.library_at(self.b).export())
        self.assertFalse((self.b / agent.CONFIG).exists())
        self.key.unlink()
        maps.create_key(self.a)
        self.assertEqual(agent.idle(self.a), "pending")
        self.assertEqual(self.head(), tip)

    def test_tampering_swapped_names_and_invalid_scope_fail_before_import(self):
        version = self.seed()
        a = agent.Replica.configured(self.a)
        b = maps.EncryptedReplica(agent.library_at(self.b))
        files = map_git.MapGit(self.a).fetch()
        name = a._path(version)
        blob = bytearray(files[name])
        blob[40] = ord("x") if blob[40] != ord("x") else ord("y")
        swapped = a._path("1"*64)
        invalid = a.cipher.encrypt(bytes.fromhex("1"*64) + b"not a valid archive")
        for data in ({name: files[name]}, {**files, name: bytes(blob)},
                     {**files, swapped: files[name]}, {**files, swapped: invalid}):
            with patch.object(map_git.MapGit, "fetch", return_value=data), self.assertRaises(ValueError):
                b.pull()
            self.assertFalse(b.library.export())

    def test_key_creation_is_local_private_exclusive_and_symlinks_are_rejected(self):
        self.assertFalse((self.a / agent.CONFIG).exists())
        self.assertEqual(self.key.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.key.stat().st_size, 64)
        with self.assertRaises(FileExistsError):
            maps.create_key(self.a)
        self.key.chmod(0o644)
        with self.assertRaises(ValueError):
            maps.EncryptedReplica(agent.library_at(self.a))
        self.key.unlink()
        self.key.symlink_to(self.b / maps.KEY_FILE)
        with self.assertRaises(OSError):
            maps.EncryptedReplica(agent.library_at(self.a))

    def test_empty_library_and_different_calibration_do_not_share(self):
        before = self.head()
        agent.configure_encrypted(self.a)
        self.assertEqual(agent.idle(self.a), "current")
        self.assertEqual(self.head(), before)
        self.seed()
        other = maps.EncryptedReplica(self.data.lib_b)
        other.pull()
        self.assertFalse(other.library.export())

    def test_explicit_cli_setup_loads_only_worker_and_can_be_disabled(self):
        from adapters.skydive import astra, task_scene
        root = self.data.root / "local-only"
        def command(option):
            with patch.object(sys, "argv", ["task_scene", option]):
                task_scene.main()
        # Simulate launchctl. No real agent, Keychain or user files.
        original = subprocess.run
        calls = []
        def background(args, *pos, **kwargs):
            if args[0] == "launchctl":
                calls.append(args[1])
                return subprocess.CompletedProcess(args, 0)
            return original(args, *pos, **kwargs)
        with (patch.object(astra, "STATE", root), patch.object(Path, "home", return_value=root),
              patch.object(sys, "platform", "darwin"), patch.object(subprocess, "run", background)):
            command("--create-map-key")
            self.assertFalse(calls)
            command("--enable-encrypted")
            self.assertIsInstance(agent.Replica.configured(root), maps.EncryptedReplica)
            agent_file = root / "Library/LaunchAgents" / (agent.LABEL + ".plist")
            plist = agent_file.read_bytes()
            self.assertNotIn((root / maps.KEY_FILE).read_bytes(), plist)
            self.assertEqual(plistlib.loads(plist)["ProgramArguments"][-1],
                             "adapters.skydive.environment_agent")
            command("--disable-sync")
            self.assertIsNone(agent.Replica.configured(root))
            self.assertTrue((root / maps.KEY_FILE).exists())
            self.assertEqual(calls, ["bootstrap", "bootout"])
