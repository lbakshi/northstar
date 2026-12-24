import unittest
from adapters.hardware import so101, so101_pulse as pulse
from adapters.hardware.so101_wrist_trial import SET
from sim.so101.serial_bus import Bus


class PulseTests(unittest.TestCase):
    def setUp(self):
        self.arm = so101.reference()
        self.pose = dict.fromkeys(so101.JOINTS, 2047)
        self.goals = self.pose.copy()
        self.writes = []
        self.log = []
        self.ns = 0
        bus = Bus(self.arm)
        self.rows = {n: dict(so101.decode(bytes(bus.images[i])), **dict(SET.values()))
                     for i,n in enumerate(so101.JOINTS, 1)}

    def read(self):
        self.ns += 7_000_000
        return {n:dict(v, torque=1, goal_counts=self.goals[n], position_counts=self.pose[n],
                       received_ns=self.ns, load_raw=0) for n,v in self.rows.items()}

    def write(self, n, v):
        self.assertEqual(abs(self.goals[n]-v), 1)
        self.writes.append((self.ns,n,v))
        self.goals[n] = self.pose[n] = v

    def travel(self, delta, pace="transit", stop=lambda: False, write=None):
        origin = self.pose.copy()
        pulse.run(pulse.Pulse(pace, delta, origin), self.arm, origin, self.read,
                  write or self.write, self.log, lambda:self.ns, stop)
        return self.log[-1]

    def test_six(self):
        delta = dict(zip(self.pose, (90,-60,25,-90,12,33)))
        report = self.travel(delta)
        self.assertEqual(report["actual"], delta)
        self.assertEqual(report["steps"], 90)
        self.assertEqual(len(set(t for t,n,v in self.writes)),90)
        self.assertEqual(report["outcome"], "endpoint")

    def test_speed(self):
        fast = self.travel({"gripper":20})["duration_ns"]
        slow = self.travel({"gripper":-20}, "precision")["duration_ns"]
        self.assertLess(fast, slow)

    def test_stopped(self):
        report = self.travel(dict.fromkeys(self.pose,20), stop=lambda:len(self.writes)>=7)
        self.assertEqual(report["outcome"], "interrupted")
        self.assertEqual(len(self.writes),7)

    def test_invalid(self):
        for d in [True,0,91,-91,1.5]:
            with self.assertRaises(ValueError):
                self.travel({"gripper":d})
        with self.assertRaises(ValueError):
            pulse.Pulse("precision", {"gripper":1}, {}).plan(self.arm,self.pose)
        self.assertFalse(self.writes)

    def test_stall(self):
        report = self.travel({"gripper":30}, write=self.goals.__setitem__)
        self.assertEqual(report["outcome"], "stalled")
        self.assertEqual(self.pose,self.goals)

    def test_fault(self):
        self.rows["gripper"]["fault"] = 1
        with self.assertRaises(ValueError):
            self.travel(dict.fromkeys(self.pose,20))
        self.assertFalse(self.writes)

    def test_stale_partial(self):
        def delay(n,v):
            self.write(n,v)
            self.ns += 31_000_000
        with self.assertRaisesRegex(ValueError,"Expired"):
            self.travel(dict.fromkeys(self.pose,20), write=delay)
        self.assertEqual(len(self.writes),1)

    def test_fault_memory(self):
        trace = [dict(identity=so101.identity(self.arm), utc_ns=1),
                 dict(phase="plan", pace="precision", origin=self.pose, delta={"gripper":4}),
                 self.read()]
        record = pulse.experience(trace)
        self.assertFalse(record["release_verified"])
        self.assertEqual(record["outcome"],"incomplete")
        self.assertEqual(record["joints"]["gripper"]["measured"],0)

    def test_spatial(self):
        from adapters.hardware.so101_skills import plan
        view = dict(arm_id=self.arm["arm_id"], frame="upright_base_mm", measured_counts=self.pose)
        for skill in ("reach","scan","lift"):
            p = plan(self.arm, view, skill, [0,0,5], "approach")
            self.assertGreater(p["predicted_mm"][2],0)
            self.assertNotIn("gripper",p["request"]["delta"])
            with self.assertRaisesRegex(ValueError,"height"):
                plan(self.arm, view, skill,[0,0,5],"approach",1000)

    def test_history(self):
        from adapters.hardware.so101_skills import recommend
        d = {"gripper":1}
        event = dict(identity=so101.identity(self.arm), payload="empty", release_verified=True,
                     outcome="endpoint", joints=dict(gripper=dict(start=2047,requested=10)))
        history = [event, event]
        self.assertEqual(recommend(self.arm,self.pose,d,history),"transit")
        self.assertEqual(recommend(self.arm,self.pose,{"gripper":-1},history),"approach")
        history.append(dict(event,outcome="stalled"))
        self.assertEqual(recommend(self.arm,self.pose,d,history),"precision")

    def test_changed_scene(self):
        from adapters.hardware.so101_skills import check_scene
        from PIL import Image
        import io
        def frame(color):
            f = io.BytesIO()
            im = Image.new("L",(80,60))
            im.paste(color,(5,5,15,15))
            im.save(f,format="PNG")
            return f
        self.assertEqual(check_scene(frame(0),frame(0)),0)
        with self.assertRaisesRegex(ValueError,"scene changed"):
            check_scene(frame(0),frame(200))
