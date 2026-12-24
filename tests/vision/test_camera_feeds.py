"""Exercise the wire formats without accessing a real feed or camera."""
import base64
from dataclasses import replace
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from threading import Thread
import unittest
from unittest.mock import patch

from adapters.vision.__main__ import load_camera
from adapters.vision.feed import read_skydive, skydive, whoosh
from adapters.vision.observer import HERE, Observer, from_scout, server
from interfaces.observations.camera import Camera, Exposure
from sim.workspace.camera_scene import jpeg


WRIST = Camera("so101-bench-01", "wrist", "virtual", 800, 600, 650, 650, 400, 300)
SCOUT = replace(WRIST, vehicle_id="whoosh-01", camera_id="fpv", fx=620, fy=620)


def arm(ms, x):
    return dict(id=WRIST.vehicle_id, capture=ms, ms=999999,
                image="data:image/jpeg;base64,"+base64.b64encode(jpeg(x)).decode(),
                row="never use servo data", faults=[True]*6)


def scout(ms, x):
    return dict(vehicle_id=SCOUT.vehicle_id, telemetry={"roll_deg":"unusable"},
                fpv_frame=dict(received_unix_ns=ms*1_000_000, receiver="fixture",
                               jpeg_base64=base64.b64encode(jpeg(x, focal=620)).decode()))


class CameraFeedTests(unittest.TestCase):
    def setUp(self):
        self.observer = Observer()
        clock = patch("adapters.vision.observer.time.time_ns", return_value=1100*1_000_000)
        self.clock = clock.start()
        self.addCleanup(clock.stop)

    def test_only_the_image_and_its_own_clock_enter_the_map(self):
        a, b = arm(100, 0), scout(200, .45)
        original = skydive(WRIST,a)
        self.assertEqual(original, skydive(WRIST,dict(a,row=[],ms=1234,attitude=None)))
        self.assertEqual(whoosh(SCOUT,b), whoosh(SCOUT,dict(b,telemetry=None)))
        self.assertEqual((original.at_ms, original.time_source), (100,"capture"))
        self.assertEqual(whoosh(SCOUT,b).time_source, "receipt")
        self.assertEqual(load_camera(HERE/"wrist-v1.json", WRIST.vehicle_id).width, 800)
        with self.assertRaises(ValueError):
            load_camera(HERE/"wrist-v1.json", SCOUT.vehicle_id)

    def test_bad_source_and_video_inputs(self):
        for sample in [dict(arm(1,0), id="wrong"), dict(arm(1,0), image="file:///photo"),
                       dict(arm(1,0), image="data:image/jpeg;base64,?")]:
            with self.assertRaises(ValueError):
                skydive(WRIST,sample)
        for sample in [dict(scout(1,0), vehicle_id="wrong"), dict(scout(1,0), fpv_frame=None)]:
            with self.assertRaises(ValueError):
                whoosh(SCOUT,sample)

    def test_latest_per_camera_order_and_expiration(self):
        o = self.observer
        frame = skydive(WRIST, arm(100,0))
        o.offer(frame)
        o.offer(replace(frame,at_ms=200))
        o.offer(replace(frame,at_ms=150))
        o.offer(replace(frame,at_ms=201,time_source="synthetic"))
        o.offer(replace(frame,at_ms=1200))
        self.assertEqual(len(o.pending), 1)
        o.process()
        self.assertEqual(o.snapshot()["at_ms"], 200)
        o.offer(frame)
        self.assertFalse(o.pending)
        self.clock.return_value = 2200*1_000_000
        self.assertIsNone(o.snapshot())
        o.offer(replace(frame, at_ms=200))
        self.assertFalse(o.pending)

    def test_both_adapters_share_a_map_without_actuator_or_telemetry_inputs(self):
        paths = []
        frames = iter([arm(200,0), arm(400,.45)])

        class MockSkydive(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass

            def do_GET(self):
                paths.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(next(frames)).encode())

        o = self.observer
        with ThreadingHTTPServer(("127.0.0.1",0),MockSkydive) as source:
            Thread(target=source.serve_forever,daemon=True).start()
            try:
                for _ in range(2):
                    o.offer(read_skydive(WRIST,source.server_port))
                    o.process()
            finally:
                source.shutdown()
        self.assertEqual(paths, ["/live","/live"])
        wrist = o.snapshot()
        self.assertEqual(wrist["status"],"mapped")
        image = scout(700,.8)
        from_scout(o,SCOUT,io.StringIO("invalid\n"+json.dumps(image)+"\n"))
        self.assertTrue(o.pending)
        o.process()
        fpv = o.snapshot()
        self.assertEqual((fpv["vehicle_id"],fpv["at_ms"],fpv["status"]),("whoosh-01",700,"mapped"))
        self.assertEqual(fpv["image"].split(",")[1],image["fpv_frame"]["jpeg_base64"])
        self.assertGreater(len(set(wrist["landmark_ids"])&set(fpv["landmark_ids"])),30)
        self.assertFalse(fpv["motion_permitted"])
        self.assertNotIn("telemetry",fpv)
        self.assertNotIn("row",fpv)

    def test_private_viewer_serves_only_current_evidence(self):
        o = self.observer
        o.offer(Exposure(WRIST,100,"capture",jpeg(0)))
        o.process()
        with server(o,0) as http:
            Thread(target=http.serve_forever,daemon=True).start()
            try:
                def request(path,method="GET",headers=None):
                    conn=HTTPConnection("127.0.0.1",http.server_port,timeout=2)
                    try:
                        conn.request(method,path,headers=headers or {})
                        result=conn.getresponse()
                        return result.status,result.getheader("Cache-Control"),result.read()
                    finally:
                        conn.close()
                self.assertIn(b"Camera map",request("/")[2])
                code,cache,data=request("/frame")
                self.assertEqual((code,cache),(200,"no-store"))
                self.assertEqual(json.loads(data)["at_ms"],100)
                self.assertEqual(request("/frame",headers={"Host":"invalid"})[0],403)
                self.assertEqual(request("/pilot")[0],404)
                self.assertEqual(request("/frame","POST")[0],501)
                self.clock.return_value=3000*1_000_000
                self.assertIsNone(json.loads(request("/frame")[2]))
            finally:
                http.shutdown()
