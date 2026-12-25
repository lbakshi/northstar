"""Offline Skydive peer contract with in-memory frames and controller outputs."""

from contextlib import nullcontext
from io import BytesIO
import json
from queue import Empty, Queue
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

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
            message = self.incoming.get(timeout=timeout)
            if message is None:
                raise EOFError("Synthetic feed closed")
            return message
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
        self.incoming.put(None)


class PeerTests(unittest.TestCase):
    def test_only_ordinary_supervised_session_opens_a_second_viewer(self):
        for permitted, scan, count in ((False, False, 1), (True, True, 1), (True, False, 2)):
            with self.subTest(permitted=permitted, scan=scan):
                initial = sample()
                feeds = [MemorySocket(initial) for _ in range(count)]
                with patch("websockets.sync.client.connect",
                           side_effect=[nullcontext(s) for s in feeds]) as connect:
                    with astra_peer.connection("test", permitted=permitted, slow_scan=scan) as peer:
                        self.assertIs(peer.socket, feeds[0])
                        self.assertEqual(peer.feeds, tuple(feeds))
                        self.assertEqual(peer.frame()["capture"], initial["capture"])
                    self.assertEqual(connect.call_count, count)
                    self.assertFalse(any(s.commands for s in feeds))

    def test_observer_cannot_supply_receipts_or_cover_a_lost_receipt(self):
        for forged in (False, True):
            with self.subTest(forged=forged):
                initial = sample()
                pilot, observer = MemorySocket(initial), MemorySocket(initial)
                stops = []
                def send(payload):
                    if payload.isdigit():
                        return
                    command = json.loads(payload)
                    pilot.commands.append(command)
                    target = [1983] + [2000]*5
                    observer.emit(sample(initial["capture"]+180, generation="second", measured=target))
                    if forged:
                        observer.incoming.put(json.dumps(dict(ok=True,seq=command["seq"])))
                pilot.send = send
                with astra_peer.Stream(pilot, stops.append, permitted=True, observer=observer) as peer:
                    with self.assertRaises(RuntimeError if forged else TimeoutError):
                        peer.move(peer.observe(), [-17, 0, 0, 0, 0, 0], lambda: False)
                    self.assertEqual(stops, [peer.window])
                    self.assertEqual(len(pilot.commands), 1)

    def test_receipt_after_observed_hold_confirms_while_fresh(self):
        initial = sample()
        pilot, observer = MemorySocket(initial), MemorySocket(initial)
        def send(payload):
            if not payload.isdigit():
                command = json.loads(payload)
                pilot.commands.append(command)
                observer.emit(sample(initial["capture"]+180, generation="second",
                                     measured=[1983] + [2000]*5))
                threading.Timer(.06, pilot.incoming.put,
                                args=(json.dumps(dict(ok=True, seq=command["seq"])),)).start()
        pilot.send = send
        with astra_peer.Stream(pilot, self.fail, permitted=True, observer=observer) as peer:
            settled = peer.move(peer.observe(), [-17, 0, 0, 0, 0, 0], lambda: False)
            self.assertEqual(settled["generation"], "second")
            self.assertEqual(len(pilot.commands), 1)

    def test_delayed_pilot_images_use_newer_pairs_without_a_second_command_path(self):
        initial = sample()
        pilot = MemorySocket(initial)
        observer = MemorySocket(initial)
        # Only the observer receives the moving/settled images. The pilot
        # still receives every command receipt, and both see the same bridge.
        observer.link = pilot.link
        pilot.emit = observer.emit
        stops = []
        with astra_peer.Stream(pilot, stops.append, permitted=True, observer=observer) as peer:
            before = peer.observe()
            settled = peer.move(before, [-17, 0, 0, 0, 0, 0], lambda: False)
            self.assertEqual(settled["row"][0][0], 1983)
            self.assertEqual([m["action"] for m in pilot.commands], ["move", "watch"])
            self.assertEqual(len(observer.acks), 3)
            self.assertEqual(observer.commands, [])
            self.assertEqual(stops, [])

    def test_both_feeds_silent_stop_once_without_replay(self):
        initial = sample()
        pilot, observer = MemorySocket(initial), MemorySocket(initial)
        pilot.emit = lambda observation: None
        stops = []
        with astra_peer.Stream(pilot, stops.append, permitted=True, observer=observer) as peer:
            with self.assertRaisesRegex(TimeoutError, "No fresh wrist frame"):
                peer.move(peer.observe(), [-17, 0, 0, 0, 0, 0], lambda: False)
            self.assertEqual(stops, [peer.window])
            self.assertEqual([m["action"] for m in pilot.commands], ["move"])
            self.assertEqual(observer.commands, [])

    def test_stalled_view_cannot_replace_newer_pose_or_hide_faults(self):
        for change in ({}, {"faults": [True] + [False]*5},
                       {"events": ["brake"]}, {"ms": 1}, {"state": "Stopped"}):
            with self.subTest(change=change):
                initial = sample()
                pilot, observer = MemorySocket(initial), MemorySocket(initial)
                with astra_peer.Stream(pilot, self.fail, permitted=True, observer=observer) as peer:
                    peer.observe()
                    capture = initial["capture"]
                    observer.emit(sample(capture + 100))
                    peer.frame(after=capture)
                    # A delayed packet is in order on its own socket, but
                    # superseded by the faster socket. Still check hazards.
                    pilot.emit(dict(sample(capture + 39), **change))
                    pilot.emit(sample(capture + 120))
                    if change:
                        with self.assertRaisesRegex(RuntimeError, "Interrupted"):
                            peer.frame(after=capture + 100)
                    else:
                        self.assertEqual(peer.frame(after=capture + 100)["capture"], capture + 120)

    def test_expired_delivery_cannot_end_idle_session_or_supply_a_command(self):
        # Model a long delivery stall followed by a fresh, later capture.
        initial = sample(10_000)
        pilot = MemorySocket(initial)
        with patch.object(astra_peer, "time") as clock:
            clock.time.return_value = 10.107
            with astra_peer.Stream(pilot, self.fail, permitted=True) as peer:
                peer.observe()
                clock.time.return_value = 10.560
                pilot.emit(sample(10_039))
                with self.assertRaises(TimeoutError):
                    peer.frame(after=10_000, timeout=.05)
                pilot.emit(sample(10_450))
                self.assertEqual(peer.observe()["capture"], 10_450)
                self.assertEqual(pilot.commands, [])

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
