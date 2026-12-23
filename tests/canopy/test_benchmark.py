import contextlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"sim/Canopy/Tools"))
import benchmark as bench


class Comparison(unittest.TestCase):
    def test_failure_cost_and_major(self):
        ok = dict(done=1, major_s=-1, wall_s=10, near_s=1, contacts=0)
        rows = [("success",ok), ("success",dict(ok,major_s=0)),
                ("timeout",ok), ("inconclusive",ok), ("interrupted",{})]
        result = bench.metrics(rows,100)
        self.assertEqual(result["safe_pct"],20)
        self.assertEqual(result["success"],2)
        self.assertEqual(result["cost_s"],82)
        self.assertEqual(result["major"],1)
        self.assertEqual(result["median_s"],10)
        self.assertIsNone(result["major_ci95"])
        self.assertIsNone(bench.metrics(rows[1:],100)["median_s"])
        self.assertGreater(bench.interval(0,4)[1],40)

    def test_first_judgment_and_deadline(self):
        with TemporaryDirectory() as tmp, patch.object(bench,"ROOT",Path(tmp)):
            folder = Path(tmp)/uuid.uuid4().hex
            folder.mkdir()
            args = SimpleNamespace(id=folder.name,verdict="success",evidence="Two views")
            bench.save(folder/"clock.json",dict(done=0))
            bench.finish(args)
            with self.assertRaises(FileExistsError):
                bench.finish(args)
            bench.save(folder/"clock.json",dict(done=1,timeout=1))
            self.assertEqual(bench.outcome(folder),"timeout")
            with self.assertRaises(SystemExit):
                bench.finish(args)

    def test_review_on_timeout(self):
        with TemporaryDirectory() as tmp, patch.object(bench,"ROOT",Path(tmp)):
            folder = Path(tmp)/uuid.uuid4().hex
            folder.mkdir()
            bench.save(folder/"run.json", {"task":"wrap"})
            bench.save(folder/"clock.json", dict(done=1, timeout=1, wall_s=30))
            a,b,c = ("view-%09d-1.png" % t for t in (500,1200,3500))
            for name in a,b,c:
                (folder/name).touch()
            args = SimpleNamespace(id=folder.name, evidence="Visible in jaws")
            for invalid in [["lift="+a],["lift="+a+","+b],["wrap="+c],
                            ["approach="+c,"grasp="+a],["approach=unknown"]]:
                args.frames=invalid
                with self.assertRaises(SystemExit):
                    bench.review(args)
            args.frames=["approach="+a,"grasp="+b,"lift="+b+","+c]
            bench.review(args)
            with self.assertRaises(FileExistsError):
                bench.review(args)
            self.assertEqual(bench.outcome(folder),"timeout")
            report = bench.progress([bench.read(folder/"review.json"),{}])
            self.assertIn("1/2",report)
            self.assertIn("lift 1 @ 3.5",report)
            self.assertIn("transport 0",report)

    def test_matched_comparison(self):
        with TemporaryDirectory() as tmp, patch.object(bench,"ROOT",Path(tmp)):
            for name,weather,major in [("fast","Wet",1),("slow","Wet",-1),("third","Fog",-1)]:
                folder = Path(tmp)/name
                folder.mkdir()
                bench.save(folder/"run.json",dict(task="wrap",weather=weather,seconds=60,
                    runtime="v1",display=[800,500],setup=name,scouts=4,sha256=name,prompt=name))
                bench.save(folder/"clock.json",dict(done=1,timeout=0,major_s=major,
                    wall_s=3 if major>0 else 40,near_s=0,contacts=0))
                bench.save(folder/"judge.json",dict(verdict="success"))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                bench.report()
            table = out.getvalue()
            self.assertEqual(table.count("Setup |"),2)
            self.assertLess(table.index("slow"),table.index("fast"))


if __name__ == "__main__":
    unittest.main()
