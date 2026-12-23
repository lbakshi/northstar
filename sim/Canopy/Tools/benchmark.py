"""Local, simulation-only Canopy trial coordinator. No pilot or hidden task oracle."""
import argparse
import fcntl
import hashlib
import json
import math
import os
import re
import subprocess
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE / "Saved/trials"
WEATHER = "Clear Mixed Overcast Gusts Wet Fog Dusk Backlit Squall".split()


def save(path, data):
    tmp = path.with_suffix(".tmp-" + uuid.uuid4().hex)
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(path)


def read(path):
    return json.loads(path.read_text()) if path.exists() else {}


def run(args):
    prompt = args.prompt.read_bytes()
    if not prompt.strip() or not args.setup.strip() or args.seconds <= 0:
        raise SystemExit("Provide a prompt, setup and positive time budget")
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / "lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        subprocess.run(["./Canopy.command", "--build"], cwd=BASE, check=True)
        token = uuid.uuid4().hex
        folder = ROOT / token
        folder.mkdir()
        source = hashlib.sha256()
        for parent in ("Source", "Physics", "Config", "Data"):
            for path in sorted((BASE / parent).rglob("*")):
                if path.is_file() and "__pycache__" not in path.parts:
                    source.update(str(path.relative_to(BASE)).encode() + b"\0")
                    source.update(path.read_bytes())
        meta = dict(task=args.task, weather=args.weather, seconds=args.seconds,
                    scouts=args.scouts, setup=args.setup, prompt=args.prompt.name,
                    sha256=hashlib.sha256(prompt).hexdigest(), runtime=source.hexdigest(),
                    revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=BASE,
                                                     text=True).strip(),
                    display=[os.getenv("CANOPY_WIDTH", "1280"), os.getenv("CANOPY_HEIGHT", "800")],
                    utc=datetime.now(timezone.utc).isoformat())
        save(folder / "run.json", meta)
        print("Trial", token, "• judge with finish", token, flush=True)
        try:
            result = subprocess.run(["./Christmas.command", "-YuleCrew", "-TrialId="+token,
                                     "-Weather="+args.weather, f"-Scouts={args.scouts}",
                                     f"-TrialSeconds={args.seconds}"], cwd=BASE)
        finally:
            save(folder / "exit.json", {"closed": True})
        report()
        if result.returncode or not read(folder / "clock.json").get("done"):
            raise SystemExit("Interrupted trial. Check run.log")


def finish(args):
    folder = ROOT / uuid.UUID(args.id).hex
    clock = read(folder / "clock.json")
    if not clock or clock["done"] or (folder / "exit.json").exists():
        raise SystemExit("Trial is not active")
    if not args.evidence.strip():
        raise SystemExit("Describe the visible evidence")
    tmp = folder / uuid.uuid4().hex
    save(tmp, dict(verdict=args.verdict, evidence=args.evidence))
    try:
        os.link(tmp, folder / "judge.json")  # First submission wins.
    finally:
        tmp.unlink()


def outcome(folder):
    clock = read(folder / "clock.json")
    if not clock.get("done"):
        return "interrupted" if (folder / "exit.json").exists() else "unfinished"
    if clock["timeout"]:
        return "timeout"
    return read(folder / "judge.json")["verdict"]


def interval(count, total):
    # Wilson score interval for exploratory independent Bernoulli trials.
    z = 1.96
    p = count/total
    center = (count + z*z/2)/(total + z*z)
    radius = z*math.sqrt(count*(1-p) + z*z/4)/(total + z*z)
    return [round(100*x, 1) for x in (center-radius, center+radius)]


def metrics(rows, budget):
    n = len(rows)
    valid = [(v,c) for v,c in rows if c.get("done")]
    clean = [c for v,c in valid if v == "success" and c["major_s"] < 0]
    majors = sum(c.get("major_s", -1) >= 0 for _,c in rows)
    # Charge the entire budget for every attempt without a verified safe finish.
    cost = (sum(c["wall_s"] for c in clean) + (n-len(clean))*budget)/n
    return dict(attempts=n, incomplete=n-len(valid), timeout=sum(v=="timeout" for v,c in valid),
                success=sum(v=="success" for v,c in valid), safe=len(clean),
                partial=sum(v=="partial" for v,c in valid),
                inconclusive=sum(v=="inconclusive" for v,c in valid),
                safe_ci95=interval(len(clean),n),
                major_ci95=interval(majors,n) if n==len(valid) else None,
                major=majors, measured=len(valid),
                safe_pct=round(100*len(clean)/n,1), major_pct_min=round(100*majors/n,1), cost_s=round(cost, 2),
                median_s=round(median(c["wall_s"] for c in clean),2) if clean else None,
                near_s=round(mean(c["near_s"] for v,c in valid),2) if valid else None,
                contacts=sum(c["contacts"] for v,c in valid))


STAGES = ("approach", "grasp", "lift", "transport", "release", "wrap")


def review(args):
    """Record only camera-confirmed milestones, even after a timeout."""
    folder = ROOT / uuid.UUID(args.id).hex
    meta = read(folder/"run.json")
    clock = read(folder/"clock.json")
    if meta.get("task") != "wrap" or not clock.get("done"):
        raise SystemExit("Review a completed wrap run")
    if not args.evidence.strip():
        raise SystemExit("Describe the observed progress")
    times = {}
    for item in args.frames:
        stage, _, frame = item.partition("=")
        if stage not in STAGES or stage in times or not frame:
            raise SystemExit("Specify each milestone once as stage=view-MILLISECONDS-FEED.png")
        files = frame.split(",")
        stamps = []
        for name in files:
            if not re.fullmatch(r"view-\d{9}-[01]\.png", name) or not (folder/name).is_file():
                raise SystemExit("Unknown onboard frame: "+name)
            stamps.append(int(name.split("-")[1])/1000)
        if max(stamps) > clock["wall_s"]+.001:
            raise SystemExit("Evidence outside run")
        if stage in ("lift","release") and max(stamps)-min(stamps)<2:
            raise SystemExit("Verify sustained support with frames at least 2s apart")
        times[stage] = dict(seconds=max(stamps), frames=files)
    ordered = [times[s]["seconds"] for s in STAGES if s in times]
    if ordered != sorted(ordered):
        raise SystemExit("Milestones must be chronological")
    if "wrap" in times and ("release" not in times or outcome(folder)!="success"):
        raise SystemExit("Wrap requires supported release and an on-time success verdict")
    with (folder/"review.json").open("x") as f:
        json.dump(dict(evidence=args.evidence, milestones=times), f, indent=2)


def progress(reviews):
    confirmed = [r["milestones"] for r in reviews if r]
    if not confirmed:
        return ""
    parts = [f"Visual review {len(confirmed)}/{len(reviews)} | confirmed @ median seconds"]
    for stage in STAGES:
        times = [r[stage]["seconds"] for r in confirmed if stage in r]
        parts.append(f"{stage} {len(times)}" + (f" @ {median(times):.1f}" if times else ""))
    return " | ".join(parts)


def report():
    groups = defaultdict(lambda: defaultdict(list))
    names = {}
    reviews = defaultdict(list)
    for path in sorted(ROOT.glob("*/run.json")):
        m = read(path)
        cohort = (m["task"],m["weather"],m["seconds"],m["runtime"],tuple(map(str,m["display"])))
        variant = (m["setup"],m["scouts"],m["sha256"])
        reviews[cohort,variant].append(read(path.parent/"review.json"))
        names[variant] = m["prompt"]
        groups[cohort][variant].append((outcome(path.parent), read(path.parent/"clock.json")))
    for (task,weather,budget,build,size), variants in groups.items():
        print(f"\n{task} | {weather} | {budget}s | {build[:10]} | {'x'.join(size)}")
        ranked = [(metrics(rows,budget),key) for key,rows in variants.items()]
        def order(item):
            r = item[0]
            return (bool(r["incomplete"]), -r["safe"]/r["attempts"],
                    r["major"]/r["attempts"], r["cost_s"], r["near_s"] or 0)
        print("Setup | scouts | prompt | N | success | safe % [95%] | major [95% rate] | "
              "median s | cost s | near s | contacts | partial | unclear | timeout | incomplete")
        for r,key in sorted(ranked,key=order):
            setup,scouts,digest = key
            print(setup, scouts, names[key]+"@"+digest[:10], r["attempts"], r["success"],
                  f'{r["safe_pct"]} {r["safe_ci95"]}',
                  f'{r["major"]} {r["major_ci95"] or "unknown"}',
                  *[r[k] if r[k] is not None else "-" for k in
                    ("median_s","cost_s","near_s","contacts","partial","inconclusive",
                     "timeout","incomplete")], sep=" | ")
            line = progress(reviews[(task,weather,budget,build,size),key])
            if line:
                print("  "+line)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True)
    start = sub.add_parser("run")
    start.add_argument("--prompt", type=Path, required=True)
    start.add_argument("--setup", required=True)
    start.add_argument("--task", choices=["wrap","star"], default="wrap")
    start.add_argument("--weather", choices=WEATHER, default="Mixed")
    start.add_argument("--seconds", type=int, default=300)
    start.add_argument("--scouts", type=int, choices=range(13), default=4)
    start.set_defaults(fn=run)
    audit = sub.add_parser("review")
    audit.add_argument("id")
    audit.add_argument("evidence")
    audit.add_argument("frames", nargs="*")
    audit.set_defaults(fn=review)
    judge = sub.add_parser("finish")
    judge.add_argument("id")
    judge.add_argument("verdict", choices=["success","partial","failed","inconclusive"])
    judge.add_argument("evidence")
    judge.set_defaults(fn=finish)
    sub.add_parser("report").set_defaults(fn=lambda _: report())
    args = parser.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
