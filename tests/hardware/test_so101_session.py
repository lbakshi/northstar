import unittest

from adapters.hardware import so101, so101_control as control, so101_pi as pi
from sim.so101.serial_bus import ColdGripperBus, _set_word, _word


class Script:
    def __init__(self, actions):
        self.actions = iter(actions)
        self.replies = []

    def open(self):
        pass

    def poll(self):
        if self.session.phase != "idle":
            if self.interrupt and abs(self.session.position - self.session.origin) >= 4:
                self.interrupt = False
                return {"op": "cancel"}
            return None
        action = next(self.actions, None)
        if isinstance(action, int):
            return dict(op="move", offset_counts=action, observed_s=self.state["observed_s"],
                        revision=self.state["revision"])
        return {"op": action} if action else None

    def reply(self, data):
        self.replies.append(data)
        if data["status"] == "ready":
            self.state = data


class Sessions(unittest.TestCase):
    def trial(self, actions, interrupt=False, degrees=4):
        arm = so101.reference()
        bus = ColdGripperBus(arm)
        for image in bus.images.values():
            _set_word(image, 42, 0)
        record = control.capture(arm, pi.TEST, simulation=True)
        stop = dict(captured_utc=record["captured_utc"], finished_s=bus.now(),
                    trace=[dict(phase="release", joint=n,
                                reading=dict(position_counts=_word(bus.images[j["id"]], 56)))
                           for n, j in arm["joints"].items()])
        self.io = Script(actions)
        self.io.interrupt = interrupt
        self.io.session = pi.AstraSession(bus, arm, record, degrees, stop, channel=self.io,
                                          now=bus.now, sleep=bus.sleep)
        result = self.io.session.run(lambda _: True)
        writes = [p for p in bus.packets if p[4] == 3]
        self.assertEqual({p[2] for p in writes}, {6})
        self.assertEqual([p[6] for p in writes if p[5] == 40], [0])
        self.assertEqual(writes[-1][5:7], bytes([40, 0]))
        self.assertEqual(result["release"], "verified-off", result["issues"])
        self.status = [d["status"] for d in self.io.replies]
        self.goals = []
        self.positions = []
        for d in self.io.replies:
            if d["status"] == "ready":
                self.assertEqual(len(d["motors"]), 6)
                jaw = d["motors"]["gripper"]
                self.assertEqual(jaw["torque"], 1)
                self.assertLessEqual(abs(jaw["position_counts"]-jaw["goal_counts"]), control.TOL)
                self.goals.append(jaw["goal_counts"] - d["origin"])
                self.positions.append(jaw["position_counts"] - d["origin"])
        return result

    def test_multiple_tasks_and_return(self):
        for sign in (1,-1):
            r = self.trial(["observe", sign*32, "observe", sign*12, "observe", "finish",
                            "observe", sign*16, "observe", "cancel", "observe", "end"],
                           degrees=sign*4)
            self.assertEqual(r["outcome"], "complete", r["issues"])
            self.assertEqual(self.goals, [0, sign*32, sign*12, 0, sign*16, 0])

    def test_cancel_in_motion(self):
        r = self.trial(["observe", 40, "observe", "end"], True)
        self.assertEqual(r["outcome"], "complete", r["issues"])
        self.assertIn("cancelling", self.status)
        self.assertEqual(self.goals, [0,0])

    def test_reject_outside_or_replayed(self):
        self.trial(["observe", -10, 100, 12, 18, "end"])
        self.assertEqual(self.status.count("rejected"), 3)

    def test_idle(self):
        r = self.trial([])
        self.assertEqual(r["reason"], "timeout", r["issues"])


    def test_expiry_even_with_observations(self):
        r = self.trial(["observe"] * 6000)
        self.assertEqual(r["reason"], "timeout")
        self.assertIn("Session expired", r["issues"])

    def test_stale_observation(self):
        self.trial(["observe"] + [None]*900 + [10, "end"])
        self.assertIn("rejected", self.status)

    def test_many_actions(self):
        r = self.trial(["observe", 8, "observe", 16]*8 + ["end"])
        self.assertEqual(r["outcome"], "complete", r["issues"])
        self.assertEqual(self.status.count("accepted"), 16)
        self.assertLessEqual(abs(r["displacement_counts"]), control.TOL)

    def test_emergency_does_not_return(self):
        self.trial(["observe", 20, "observe"])
        self.assertEqual(self.goals, [0, 20])
        self.assertEqual(self.io.session.expected["gripper"]["goal_counts"],
                         self.io.session.origin+20)

    def test_camera_client_over_private_socket(self):
        import tempfile
        from concurrent.futures import ThreadPoolExecutor
        from pathlib import Path
        from unittest.mock import patch
        import select
        import sys
        import json
        from adapters.hardware import so101_session as adapter

        with tempfile.TemporaryDirectory(dir="/tmp") as tmp, ThreadPoolExecutor(1) as worker:
            folder = Path(tmp)
            channel = adapter.Channel(folder)
            channel.open()
            self.addCleanup(channel.close)

            def capture(cmd, **kwargs):
                Path(cmd[-1]).write_bytes(b"frame")

            def respond(data):
                self.assertTrue(select.select([channel.sock], [], [], 2)[0])
                msg = channel.poll()
                channel.reply(data)
                return msg

            state = dict(status="ready", revision=3, motors={"gripper": {"position_counts": 1518}})
            with patch.object(adapter.subprocess, "run", capture), patch("builtins.print"):
                with patch.object(sys, "argv", ["client", tmp, "observe"]):
                    future = worker.submit(adapter.main)
                    for stamp in (1, 2):
                        self.assertEqual(respond(dict(state, observed_s=stamp)), {"op": "observe"})
                    future.result()
                self.assertEqual(json.loads((folder/"view.json").read_text())["observed_s"], 2)
                with patch.object(sys, "argv", ["client", tmp, "move", "--offset-counts", "5"]):
                    future = worker.submit(adapter.main)
                    self.assertEqual(respond({"status": "accepted"}),
                                     dict(op="move", revision=3, observed_s=2, offset_counts=5))
                    future.result()
            channel.close()
