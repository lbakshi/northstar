"""Pure transport arbitration with a fake stationary arm. No device connection."""
import time
import unittest
from types import SimpleNamespace

from ownership import Ownership, HEARTBEAT, INVITE, SESSION


class LeaseTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.sent = []
        stamp = int(time.time()*1000)
        self.link = SimpleNamespace(
            sample=dict(state="Holding", busy=[], capture=stamp, ms=stamp),
            command=lambda message, client: self.sent.append((message, client)),
        )
        self.gate = Ownership(self.link, lambda: self.now)

    def admin(self, op):
        return self.gate.access("admin", None, dict(op=op, window="mac"))

    def claim(self, token):
        return self.gate.access("guest", None, dict(op="accept", token=token))["session"]

    def test_exclusive(self):
        token = self.admin("Invite")["token"]
        for role in ("peer","guest","astra"):
            with self.assertRaises(ValueError):
                self.gate.access(role, None, dict(op="Manual", window="x"))
        session = self.claim(token)
        with self.assertRaises(ValueError):
            self.claim(token)
        gate = self.gate
        state = gate.access("guest", session, dict(op="status",window="one"))
        self.assertTrue(state["mine"])
        self.assertFalse(gate.access("guest",session,dict(op="status",window="two"))["mine"])
        msg = dict(action="move", lease=state["lease"])
        for role, window, key in [("guest","two",session), ("guest","one","fake"),
                                  ("admin","one",None), ("astra","one",None), ("peer","one",None)]:
            with self.assertRaises(ValueError):
                gate.command(msg, ("peer",window), role=role,session=key)
        with self.assertRaises(ValueError):
            gate.command(dict(msg,action="resume"),("peer","one"),role="guest",session=session)
        gate.command(msg, ("peer","one"), role="guest", session=session)
        self.assertEqual(self.sent[0][0], {"action":"move"})
        self.now += 2
        self.admin("Take back")
        with self.assertRaises(ValueError):
            gate.command(msg, ("peer","one"),role="guest",session=session)
        self.assertFalse(gate.access("guest",session,dict(op="valid"))["valid"])

    def test_password_takeover(self):
        def take(window):
            return self.gate.access("peer", None, dict(op="Take over", window=window, visible=True))
        session = self.claim(self.admin("Invite")["token"])
        with self.assertRaises(ValueError):
            self.gate.access("guest", session, dict(op="Take over", window="g", visible=True))
        a = take("one")
        self.assertTrue(a["mine"] and a["peer"] and not a["admin"])
        self.assertFalse(self.gate.access("guest",session,dict(op="valid"))["valid"])
        b = take("two")
        self.assertNotEqual(a["lease"], b["lease"])
        self.assertFalse(self.sent)
        with self.assertRaises(ValueError):
            self.gate.command(dict(action="move",lease=a["lease"]),("peer","one"),role="peer")
        with self.assertRaises(ValueError):
            self.gate.access("peer",None,dict(op="Release",window="one",lease=a["lease"]))
        self.gate.command(dict(action="move",lease=b["lease"]),("peer","two"),role="peer")
        self.link.sample.update(state="Moving",busy=[0])
        self.assertFalse(take("one")["mine"])
        self.assertEqual(self.sent[-1][0],{"action":"stop"})
        self.now += 2
        self.link.sample.update(state="Stopped",busy=[])
        new = take("one")
        self.assertTrue(new["mine"])
        self.assertEqual(len(self.sent),2)
        self.gate.access("peer",None,dict(op="Release",window="one",lease=new["lease"]))
        self.assertEqual(self.gate.mode,"Observe")

    def test_disconnect(self):
        self.admin("Astra")
        access = self.gate.access("astra",None,dict(op="status",window="pi"))
        self.gate.command(dict(action="move", lease=access["lease"]), ("local","pi"))
        self.link.sample.update(state="Moving",busy=[0])
        with self.assertRaises(ValueError):
            self.admin("Invite")
        self.now += HEARTBEAT
        self.gate.expire()
        self.assertEqual(self.sent[-1][0],{"action":"stop"})
        self.assertEqual(self.gate.mode,"Observe")
        self.gate.command(dict(action="stop"),("local","pi"))

    def test_expiry(self):
        token = self.admin("Invite")["token"]
        self.now += INVITE
        with self.assertRaises(ValueError):
            self.claim(token)
        session = self.claim(self.admin("Invite")["token"])
        for _ in range(SESSION//5):
            self.gate.access("guest",session,dict(op="status",window="w",visible=True))
            self.now += 5
        self.assertFalse(self.gate.access("guest",session,dict(op="valid"))["valid"])

    def test_reacquisition(self):
        old = self.admin("Manual")["lease"]
        self.admin("Observe")
        self.admin("Manual")
        with self.assertRaises(ValueError):
            self.gate.command(dict(action="move",lease=old),("local","mac"),role="admin")
        self.link.sample = None
        with self.assertRaises(ValueError):
            self.admin("Astra")
        self.assertEqual(self.admin("Take back")["mode"],"Observe")


if __name__ == "__main__":
    unittest.main()
