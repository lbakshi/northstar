"""Offline Skydive peer contract with in-memory frames and controller outputs."""

from io import BytesIO
import json
from queue import Empty, Queue
import time
from types import SimpleNamespace
import unittest

from PIL import Image

from adapters.skydive import astra_peer, bridge, stream
from adapters.skydive.server import valid


def wrist_jpeg(color=(100, 110, 120)):
    output = BytesIO()
    Image.new("RGB", (800, 600), color).save(output, format="JPEG")
    return output.getvalue()


JPEG = wrist_jpeg()


def sample(capture=None, *, generation="first", measured=None, goals=None,
           jpeg=JPEG, state="Holding", busy=None, result="Settled synthetic target"):
    capture = round(time.time() * 1000) - 200 if capture is None else capture
    measured = [2000] * 6 if measured is None else measured
    goals = measured[:] if goals is None else goals
    return {
        "id": astra_peer.ARM, "pilot": True, "pilot_socket": True,
        "capture": capture, "ms": capture, "generation": generation,
        "row": [measured, goals, [0] * 6, [25] * 6, [0] * 6],
        "bounds": [[-30, 30] for _ in range(6)],
        "torque": [1] * 6, "faults": [False] * 6, "state": state,
        "dragging": None, "busy": [] if busy is None else busy,
        "events": [], "result": result, "jpeg": jpeg,
    }


class MemorySocket:
    """Exercise real Stream._receive and stream.pilot_reply, without I/O."""

    def __init__(self, initial, *, settle=True, refuse=False):
        self.incoming = Queue()
        self.commands = []
        self.acks = []
        self.controller = []
        self.link = bridge.Bridge(True, valid, astra_peer.ARM)
        self.link.send = self.controller.append
        self.handler = SimpleNamespace(local_host=lambda: True,
                                       stream_allowed=lambda: True, remote=True)
        self.initial = initial
        self.settle = settle
        self.refuse = refuse
        self.emit(initial)

    def emit(self, observation):
        if "slow_scan" in self.initial and observation is not self.initial:
            observation["slow_scan"] = dict(self.initial["slow_scan"], active=observation["state"] != "Holding")
        self.link.sample = observation
        self.link.observed[observation["capture"]] = (
            observation["generation"], observation["row"][:2]
        )
        metadata = {key: value for key, value in observation.items() if key != "jpeg"}
        self.incoming.put(json.dumps(metadata).encode() + b"\n" + observation["jpeg"])

    def recv(self, timeout=2):
        try:
            return self.incoming.get(timeout=timeout)
        except Empty:
            raise TimeoutError("No synthetic frame")

    def send(self, payload):
        if payload.isdigit():
            self.acks.append(payload)
            return
        message = json.loads(payload)
        self.commands.append(message)
        if message["action"] in ("move", "scan") and self.refuse:
            self.link.enabled = False
        reply = stream.pilot_reply(self.handler, self.link, payload)
        self.incoming.put(reply)
        if message["action"] in ("move", "scan") and not self.refuse:
            self.emit(sample(self.initial["capture"] + 130, state="Moving",
                             busy=[0], result="Moving synthetic target",
                             goals=self.initial["row"][1]))
        elif message["action"] == "watch" and self.settle:
            delta = self.commands[0]["delta"]
            target = [a + b for a, b in zip(self.initial["row"][1], delta)]
            if self.commands[0]["action"] == "scan":
                target[0] = self.initial["row"][0][0] + delta[0]
            self.emit(sample(self.initial["capture"] + 180, generation="second",
                             measured=target, goals=target))

    def close(self):
        pass


class PeerTests(unittest.TestCase):
    def test_one_scan_preserves_the_screened_target_without_a_move_fallback(self):
        initial = sample(goals=[2001] + [2000] * 5)
        initial.update(slow_scan=dict(version=1, limit_counts=64, active=False),
                       bounds=[[-100, 100]] * 6)
        socket = MemorySocket(initial)
        stops = []
        with astra_peer.Stream(socket, stops.append, permitted=True, slow_scan=True) as peer:
            before = peer.observe()
            for delta in ([0,0,0,0,0,1], [64,0,0,0,0,0], [-1,0,0,0,0,0]):
                with self.assertRaises(ValueError):
                    peer.move(before, delta, lambda: False)
            self.assertEqual(socket.commands, [])
            after = peer.move(before, [63,0,0,0,0,0], lambda: False)
            self.assertEqual(after["row"][0], [2064] + [2000] * 5)
            with self.assertRaisesRegex(ValueError, "one bounded pan"):
                peer.move(after, [-5,0,0,0,0,0], lambda: False)
        self.assertEqual([m["action"] for m in socket.commands], ["scan", "watch"])
        self.assertEqual(socket.commands[0]["delta"], [64] + [0] * 5)
        self.assertEqual(stops, [])

    def test_older_pilot_and_refused_scan_never_issue_regular_move(self):
        initial = sample()
        socket = MemorySocket(initial)
        with astra_peer.Stream(socket, self.fail, permitted=True, slow_scan=True) as peer:
            with self.assertRaisesRegex(ValueError, "unavailable"):
                peer.observe()
        self.assertEqual(socket.commands, [])
        initial = sample()
        initial["slow_scan"] = dict(version=1, limit_counts=64, active=False)
        socket = MemorySocket(initial, refuse=True)
        stops = []
        with astra_peer.Stream(socket, stops.append, permitted=True, slow_scan=True) as peer:
            with self.assertRaises(RuntimeError):
                peer.move(peer.observe(), [15,0,0,0,0,0], lambda: False)
        self.assertEqual([m["action"] for m in socket.commands], ["scan"])
        self.assertEqual(stops, [peer.window])

    def test_supervised_move_watches_and_waits_for_ack_and_settle(self):
        initial = sample()
        socket = MemorySocket(initial)
        stops = []
        with astra_peer.Stream(socket, stops.append, permitted=True) as peer:
            before = peer.observe()
            settled = peer.move(before, [4, -2, 0, 0, 0, 0], lambda: False)
        self.assertEqual([entry["action"] for entry in socket.commands], ["move", "watch"])
        self.assertEqual(socket.commands[0]["pose"], initial["row"][0])
        self.assertEqual(socket.commands[0]["goals"], initial["row"][1])
        self.assertEqual(socket.commands[0]["delta"], [4, -2, 0, 0, 0, 0])
        self.assertEqual(socket.commands[1]["capture"], initial["capture"] + 130)
        self.assertEqual([entry["seq"] for entry in socket.commands], [1, 2])
        self.assertEqual({entry["window"] for entry in socket.commands}, {socket.commands[0]["window"]})
        self.assertEqual([entry["action"] for entry in socket.controller],
                         ["watch", "move", "watch"])
        self.assertEqual(settled["row"][0][:2], [2004, 1998])
        self.assertEqual(settled["row"][1], settled["row"][0])
        self.assertEqual(len(socket.acks), 3)
        self.assertEqual(stops, [])

    def test_observe_refuses_nonidle_or_stale_sample(self):
        for change in ({"state": "Moving"}, {"busy": [0]},
                       {"capture": 1, "ms": 1}, {"pilot": False}):
            with self.subTest(change=change):
                current = sample()
                current.update(change)
                peer = astra_peer.Stream(SimpleNamespace(), lambda _: None, permitted=True)
                peer.latest = current
                with self.assertRaises(ValueError):
                    peer.observe()

    def test_changed_frame_and_bounds_refuse_without_command(self):
        for change in ({"jpeg": wrist_jpeg((200, 10, 10))},
                       {"bounds": [[-1, 1]] * 6}):
            with self.subTest(change=list(change)):
                initial = sample()
                socket = MemorySocket(initial)
                peer = astra_peer.Stream(socket, lambda _: None, permitted=True)
                peer.latest = initial
                before = peer.observe()
                current = sample(initial["capture"] + 1)
                current.update(change)
                peer.latest = current
                with self.assertRaises(ValueError):
                    peer.move(before, [4, 0, 0, 0, 0, 0], lambda: False)
                self.assertEqual(socket.commands, [])

    def test_no_grant_or_out_of_bounds_refuses_without_command(self):
        initial = sample()
        socket = MemorySocket(initial)
        peer = astra_peer.Stream(socket, lambda _: None)
        peer.latest = initial
        before = peer.observe()
        with self.assertRaises(PermissionError):
            peer.move(before, [1, 0, 0, 0, 0, 0], lambda: False)
        peer.permitted = True
        with self.assertRaises(ValueError):
            peer.move(before, [25, 0, 0, 0, 0, 0], lambda: False)
        with self.assertRaises(ValueError):
            peer.move(before, [31, 0, 0, 0, 0, 0], lambda: False)
        self.assertEqual(socket.commands, [])

    def test_bridge_refusal_stops_after_attempted_send(self):
        initial = sample()
        socket = MemorySocket(initial, refuse=True)
        stops = []
        with astra_peer.Stream(socket, stops.append, permitted=True) as peer:
            before = peer.observe()
            with self.assertRaisesRegex(RuntimeError, "Interrupted Skydive stream"):
                peer.move(before, [2, 0, 0, 0, 0, 0], lambda: False)
            self.assertEqual(stops, [peer.window])
        self.assertEqual([entry["action"] for entry in socket.commands], ["move"])
        self.assertEqual(socket.controller, [])

    def test_cancellation_after_send_uses_independent_stop(self):
        initial = sample()
        socket = MemorySocket(initial, settle=False)
        stops = []
        calls = 0

        def cancelled():
            nonlocal calls
            calls += 1
            return calls >= 2

        with astra_peer.Stream(socket, stops.append, permitted=True) as peer:
            before = peer.observe()
            with self.assertRaisesRegex(InterruptedError, "Cancelled during travel"):
                peer.move(before, [2, 0, 0, 0, 0, 0], cancelled)
            self.assertEqual(stops, [peer.window])
        self.assertEqual([entry["action"] for entry in socket.commands], ["move"])


if __name__ == "__main__":
    unittest.main()
