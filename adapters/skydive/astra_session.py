"""One bounded goal, with visual feedback after each model-selected action."""

from base64 import b64encode
from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
import time

from coordination.astra.director import Director
from .astra_model import decide
from .astra_peer import same_scene

ROOT = Path(__file__).resolve().parents[2]
VISION = ROOT / "adapters/vision/Saved/venv/bin/python"


@dataclass(frozen=True)
class GoalResult:
    outcome: str
    moves: int
    reason: str


@dataclass
class RunProgress:
    """Per-run facts only. An attempted move may still be rejected before send."""
    stage: str = "confirming the GitHub task"
    attempted: int = 0
    confirmed: int = 0
    interruption: str = ""


def spatial(frames, extra=None):
    # Vision and MuJoCo have separate pinned Python environments.
    views = [dict(id=s["id"], capture=s["capture"], jpeg=b64encode(s["jpeg"]).decode(),
                  source="synthetic" if s.get("simulation") else "capture") for s in frames]
    if extra:
        try:
            if extra.is_file() and extra.stat().st_size <= 11_000_000:
                views[-1]["extra"] = json.loads(extra.read_bytes())
        except (OSError, ValueError, RecursionError):
            pass
    result = subprocess.run([str(VISION), "-B", "-m", "adapters.vision.astra_views"],
                            input=json.dumps(views), text=True, capture_output=True,
                            cwd=ROOT, check=True, timeout=10)
    summary = json.loads(result.stdout)
    if summary["at_ms"] != frames[-1]["capture"] or summary["motion_permitted"] is not False:
        raise ValueError("Unpaired visual summary")
    return summary


def screen_path():
    from sim.so101.planning.bench import Bench
    from sim.so101.twin.profile import model_angles_deg
    bench = Bench([])

    def check(s, delta):
        # Nominal table and self only. This cannot certify unknown obstacles.
        goal = [g+d for g, d in zip(s["row"][1], delta, strict=True)]
        if not bench.clear(model_angles_deg(bench.model, s["row"][0]),
                           model_angles_deg(bench.model, goal)):
            raise ValueError("Nominal table or self collision")
    return check


def run_goal(arm, goal, steps, guard, *, physical=False, memory=None,
             model=decide, mapper=spatial, announce=print, public_result=False,
             progress=None) -> GoalResult:
    """Guard rechecks the issue before submission and polls during long calls."""
    progress = progress or RunProgress()
    progress.stage = "preparing the session and movement checks"
    previous = []
    if memory and memory.exists():
        previous = json.loads(memory.read_text())
        if not isinstance(previous, list) or not all(isinstance(v, str) for v in previous):
            raise ValueError("Invalid local outcomes")
    scan = physical and getattr(arm, "slow_scan", False) is True
    director = Director(goal, max_steps=1 if scan else steps, max_counts=64 if scan else 24,
                        lessons=previous)
    screen = screen_path() if physical else None
    frames = []
    started = time.monotonic()

    def cancelled():
        if guard.cancelled():
            return True
        if time.monotonic() - started >= 300:
            progress.interruption = "The five-minute session limit expired."
        elif getattr(arm, "error", None) is not None:
            progress.interruption = "The controller feedback stream was interrupted."
        return bool(progress.interruption)

    def check():
        if cancelled():
            raise InterruptedError("Session cancelled, expired or disconnected")

    while True:
        check()
        progress.stage = "checking the wrist view and arm status"
        sample = arm.observe()
        if physical == bool(sample.get("simulation")):
            raise ValueError("Wrong observation mode")
        frames = (frames + [sample])[-5:]
        announce("Inspecting wrist view and measured joints")
        progress.stage = "analyzing the wrist view"
        summary = mapper(frames)
        if scan:
            # Preserve the real observation for the scene and collision
            # checks. Only the advisor sees the restricted action space.
            lo, hi = sample["bounds"][0]
            error = sample["row"][1][0] - sample["row"][0][0]
            pan = [max(lo, -64, lo-error, -64-error), min(hi, 64, hi-error, 64-error)]
            advice = dict(sample, bounds=[pan] + [[0, 0]] * 5)
            prompt = ("Slow scan only. Choose at most one shoulder_pan offset within the "
                      "reported bounds for another view. Keep the other five offsets zero. "
                      "After that view, report done or stop.\n" + director.prompt(advice, summary))
        else:
            prompt = director.prompt(sample, summary)
        if public_result:
            prompt = ("For done or stop, the reason will be public on GitHub. In one short sentence, "
                      "describe the visible result or what prevented completion. Omit personal "
                      "information, prior lessons, unrelated text, identifiers, links and telemetry.\n"
                      + prompt)
        check()
        announce(f"Deciding · {summary['status']} · {summary['tracked_features']} tracked features")
        progress.stage = "requesting a decision from the model"
        reply = model(prompt, sample["jpeg"], cancelled)
        progress.stage = "validating the proposed action"
        request = director.accept(reply)
        check()
        action = request["action"]
        announce(action.title() + " · " + request["reason"])
        if action == "stop":
            return GoalResult("stopped", director.steps, request["reason"])
        progress.stage = "rechecking the task authorization"
        guard.confirm()
        check()
        if action == "done":
            if physical:
                progress.stage = "verifying the final scene"
                same_scene(sample, arm.observe())
            return GoalResult("done", director.steps, request["reason"])
        if screen:
            progress.stage = "checking the proposed path for collisions"
            screen(arm.observe(), request["delta"])
        check()
        progress.stage = "attempting a movement and checking controller feedback"
        progress.attempted += 1
        feedback = arm.move(sample, request["delta"], cancelled)
        departure = getattr(arm, "departure", None)
        if departure and departure["capture"] > sample["capture"]:
            frames.append(departure)
        lesson = director.feedback(feedback)
        progress.confirmed += 1
        progress.stage = "recording the movement feedback locally"
        if memory:
            temp = memory.with_suffix(".new")
            temp.write_text(json.dumps(director.lessons))
            temp.replace(memory)
        announce(lesson)
        check()
