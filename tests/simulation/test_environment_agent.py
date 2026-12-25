"""Automatic task handoff and idle retry, with temporary Git repositories only."""

import os
from pathlib import Path
import plistlib
import subprocess
import sys
import unittest
from unittest.mock import patch

from adapters.skydive import astra_session, environment_agent as agent
from adapters.skydive.astra_guard import Guard
from tests.simulation import test_environment_sync as exchange


class AutomaticExchange(unittest.TestCase):
    def setUp(self):
        self.fixture = exchange.EnvironmentSyncTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.origin = self.fixture.bare
        self.privacy = self.enterContext(patch.object(agent.transport, "_privacy",
                                          return_value=(str(self.origin), "main")))
        self.a = self.fixture.lib_a.root
        self.b = self.fixture.lib_b.root
        agent.configure(self.a, self.fixture.first)
        agent.configure(self.b, self.fixture.second)

    def tip(self):
        return exchange.git(self.origin, "rev-parse", "main")

    def test_offline_finish_fresh_process_and_idle_reconnection(self):
        seed = self.tip()
        self.privacy.side_effect = RuntimeError("offline")
        with agent.around_task(self.a):
            version = agent.library_at(self.a).save(exchange.ENVIRONMENT, exchange.ROWS_A)
            self.assertEqual(agent.idle(self.a), "busy")
        self.assertTrue((self.a / agent.WAKE).is_file())
        self.assertEqual(agent.idle(self.a), "pending")
        self.assertEqual(self.tip(), seed)
        # Only the privacy response is faked in the new process. The worker
        # itself fetches, reconciles and pushes to our temporary bare remote.
        code = """from pathlib import Path
import sys
from unittest.mock import patch
from adapters.skydive import environment_agent as worker
root = Path(sys.argv[1])
assert worker.Replica.configured(root).pending()
with patch.object(worker.transport, "_privacy", return_value=(sys.argv[2], "main")):
    assert worker.idle(root) == "current"
    assert not worker.Replica.configured(root).pending()
"""
        environment = {**os.environ, **agent.agent_description(self.a)["EnvironmentVariables"]}
        subprocess.run([sys.executable, "-B", "-c", code, str(self.a), str(self.origin)],
                       cwd=Path(__file__).resolve().parents[2], env=environment, check=True)
        published = self.tip()
        self.assertNotEqual(published, seed)
        self.privacy.side_effect = None
        self.privacy.reset_mock()
        self.assertEqual(agent.idle(self.a), "current")
        self.privacy.assert_not_called()
        with agent.around_task(self.b):
            self.assertIn(version, agent.library_at(self.b).export())
        self.assertFalse((self.b / agent.WAKE).exists())
        self.assertEqual(agent.idle(self.b), "current")
        self.assertEqual(self.tip(), published)

    def test_two_offline_tasks_keep_both_heads_and_no_duplicate_publication(self):
        env = exchange.ENVIRONMENT
        with agent.around_task(self.a):
            base = agent.library_at(self.a).save(env, exchange.ROWS_A)
        self.assertEqual(agent.idle(self.a), "current")
        with agent.around_task(self.b):
            right = agent.library_at(self.b).save(env, exchange.ROWS_B, parent=base)
        with agent.around_task(self.a):
            left = agent.library_at(self.a).save(env, exchange.ROWS_C, parent=base)
        self.assertEqual(agent.idle(self.a), "current")
        self.assertEqual(agent.idle(self.b), "conflict")
        tip = self.tip()
        with agent.around_task(self.a):
            library = agent.library_at(self.a)
            self.assertEqual(set(library.export()), {base, left, right})
            self.assertEqual(library.conflicts(), {env})
            self.assertFalse(library.heads())
        self.assertEqual(agent.idle(self.a), "current")
        self.assertEqual(self.tip(), tip)

    def test_worker_finds_unacknowledged_archive_even_without_exit_notification(self):
        agent.library_at(self.a).save(exchange.ENVIRONMENT, exchange.ROWS_A)
        self.assertFalse((self.a / agent.WAKE).exists())
        self.assertTrue(agent.Replica.configured(self.a).pending())
        self.assertEqual(agent.idle(self.a), "current")
        self.assertFalse(agent.Replica.configured(self.a).pending())

    def test_agent_configuration_only_starts_observation_exchange(self):
        desc = plistlib.loads(plistlib.dumps(agent.agent_description(self.a)))
        self.assertEqual(desc["ProgramArguments"][-1], "adapters.skydive.environment_agent")
        self.assertTrue(desc["RunAtLoad"])
        self.assertEqual(desc["StartInterval"], 60)
        self.assertEqual(desc["WatchPaths"], [str(self.a / agent.WAKE)])
        self.assertEqual((self.a / agent.CONFIG).stat().st_mode & 0o777, 0o600)
        with patch.dict("os.environ", NORTHSTAR_WORKSPACE="different-scope"):
            self.assertEqual(agent.idle(self.a), "inactive")

    def test_both_task_routes_pull_before_observing_and_exclude_practice(self):
        for physical, public in ((True, False), (True, True), (False, False)):
            with self.subTest(physical=physical, public=public):
                events = []
                def work(*args, **kwargs):
                    events.append("task")
                    if physical:
                        self.assertEqual(agent.idle(self.a), "busy")
                    return "synthetic"
                with (patch.object(agent.Replica, "pull", side_effect=lambda: events.append("pull")),
                      patch.object(agent.Replica, "notify", side_effect=lambda: events.append("wake")),
                      patch.object(astra_session, "_run_goal", side_effect=work), Guard() as guard):
                    astra_session.run_goal(None, "No motion", 1, guard, physical=physical,
                                            memory=self.a / "memory.json", public_result=public)
                self.assertEqual(events, ["pull", "task", "wake"] if physical else ["task"])

    def test_task_failure_wakes_worker_without_hiding_original_error(self):
        with self.assertRaises(InterruptedError):
            with agent.around_task(self.a):
                agent.library_at(self.a).save(exchange.ENVIRONMENT, exchange.ROWS_A)
                raise InterruptedError("cancelled")
        self.assertTrue((self.a / agent.WAKE).exists())
        self.assertEqual(agent.idle(self.a), "current")
