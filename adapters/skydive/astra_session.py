"""One bounded goal, with visual feedback after each model-selected action."""

from base64 import b64encode
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import time

from coordination.astra.director import Director
from coordination.astra.view_choice import choose_view
from .astra_model import decide
from .astra_peer import ViewChanged, same_scene
from .framing_evidence import inspect_framing, validate_evidence
from .framing_session import CameraPlan, INSTRUCTIONS, PRACTICE_INSTRUCTIONS, framing_goal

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
    live_snapshot = views[-1].get("extra")
    if isinstance(live_snapshot, dict) and live_snapshot.get("schema") == "skydive-map-v1":
        views[-1].pop("extra")
    else:
        live_snapshot = None
    result = subprocess.run([str(VISION), "-B", "-m", "adapters.vision.astra_views"],
                            input=json.dumps(views), text=True, capture_output=True,
                            cwd=ROOT, check=True, timeout=10)
    summary = json.loads(result.stdout)
    if summary["at_ms"] != frames[-1]["capture"] or summary["motion_permitted"] is not False:
        raise ValueError("Unpaired visual summary")
    if live_snapshot is not None:
        from .astra_map import planning_context
        summary["live_map_history"] = planning_context(live_snapshot, frames[-1])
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


def observation_only(goal):
    return bool(re.search(
        r"\b(?:observation|observe|view|watch|look|read)[ -]only\b|"
        r"\b(?:no (?:motion|movement|moves?)|without (?:moving|motion)|"
        r"(?:do not|don't|don’t|never) (?:move|turn|rotate|scan)|stay still|hold position)\b|"
        r"^\s*(?:please\s+)?(?:observe|describe|identify|report|watch|read|what|is there|"
        r"can you see|tell me|look at|show me)\b",
        goal, re.I))


def run_goal(arm, goal, steps, guard, *, physical=False, memory=None,
             model=decide, mapper=spatial, announce=print, public_result=False,
             progress=None, attended_framing=False, watch_strand=False,
             inspector=inspect_framing) -> GoalResult:
    """Guard rechecks the issue before submission and polls during long calls."""
    from .environment_agent import around_task

    started = time.monotonic()
    if guard.cancelled():
        raise InterruptedError("Task cancelled")
    with around_task(memory.parent if physical and memory else None):
        return _run_goal(arm, goal, steps, guard, physical=physical, memory=memory,
                         model=model, mapper=mapper, announce=announce,
                         public_result=public_result, progress=progress, started=started,
                         attended_framing=attended_framing, watch_strand=watch_strand,
                         inspector=inspector)


def _run_goal(arm, goal, steps, guard, *, physical, memory, model, mapper,
              announce, public_result, progress, started, attended_framing, watch_strand,
              inspector):
    from .mapped_path import MappedPath
    from .strand_depth import StrandDepth
    from .task_scene import TaskScene

    progress = progress or RunProgress()
    progress.stage = "preparing the session and movement checks"
    previous = []
    if memory and memory.exists():
        previous = json.loads(memory.read_text())
        if not isinstance(previous, list) or not all(isinstance(v, str) for v in previous):
            raise ValueError("Invalid local outcomes")
    scan = physical and getattr(arm, "slow_scan", False) is True
    if attended_framing and (not physical or scan or steps > 6):
        raise ValueError("Invalid attended framing mode")
    if physical and watch_strand and not attended_framing:
        raise ValueError("Strand check requires an attended camera task")
    director = Director(goal, max_steps=1 if scan else steps, max_counts=64 if scan else 24,
                        lessons=previous)
    screen = screen_path() if physical else None
    scene = TaskScene(physical=physical, root=memory.parent if memory else None,
                      publish=getattr(arm, "publish_scene", None))
    stationary = observation_only(goal)
    framing = None
    if not scan and not stationary and (attended_framing or framing_goal(goal)):
        framing = CameraPlan(attended=attended_framing, watch_strand=watch_strand)
        # Only a conflict-free physical scene can access the private tip cache.
        depth = StrandDepth(scene.store if not scene.conflicts else None)
        tip_depth = None
        detail_center = None
        refreshed = False
    mapped = MappedPath() if framing else None
    # Only a local simulator can supply path rollouts. Never infer this
    # capability from goal text, an image, a saved map or peer metadata.
    practice_sweeps = None if physical else getattr(arm, "practice_sweeps", None)
    # Retain mapped hazards for this task even if a later appearance mismatch
    # removes them from the displayed scene. Occlusion does not clear a path.
    hazards = {tuple(row[:3]): row for row in scene.rows}
    exploratory = 0
    last_view = None
    frames = []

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

    def nominal(s, delta):
        if physical:
            try:
                screen(s, delta)
            except ValueError as exc:
                if str(exc) in ("Nominal table or self collision", "Pose outside joint limits"):
                    return False
                raise
            return True
        from sim.so101.twin.profile import model_angles_deg
        checker = arm.checker
        end = [a+b for a,b in zip(s["row"][1], delta, strict=True)]
        return checker.clear(model_angles_deg(checker.model, s["row"][0]),
                             model_angles_deg(checker.model, end))

    def assess(delta):
        check()
        report = mapped.assess(sample, delta, rows,
                               tracking_limits=framing.tracking_limits if framing else (2,) * 6)
        if not report["blocked"] and not nominal(sample, delta):
            report.update(blocked=True, reason="Nominal obstacle or joint limit")
        return framing.directional_check(sample, delta, report) if framing else report

    def clear(delta):
        if cancelled():
            return False
        return not assess(delta)["blocked"] if mapped else nominal(sample, delta)

    def verify_path(current, delta):
        check()
        screen(current, delta)
        if framing:
            travel = [g+d-m for m, g, d in zip(*current["row"][:2], delta, strict=True)]
            if max(map(abs, travel)) > 24 or sum(map(abs, travel)) > 32:
                raise ValueError("Measured framing travel exceeds limits")
        report = mapped.assess(current, delta, rows,
                               tracking_limits=framing.tracking_limits if framing else (2,) * 6)
        if report["blocked"]:
            raise ValueError("Mapped path veto before movement")
        if framing and framing.directional_check(current, delta, report)["blocked"]:
            raise ValueError("Strand direction veto before movement")
        check()
        progress.attempted += 1

    def observe_scene(s):
        summary = scene.observe(s, cancelled=cancelled) if practice_sweeps else scene.observe(s)
        hazards.update((tuple(row[:3]), row) for row in scene.rows)
        return summary

    while True:
        check()
        progress.stage = "checking the wrist view and arm status"
        sample = arm.observe()
        if physical == bool(sample.get("simulation")):
            raise ValueError("Wrong observation mode")
        if physical and framing:
            sample = framing.measured_start(arm, sample)
            check()
        frames = (frames + [sample])[-5:]
        announce("Inspecting wrist view and measured joints")
        progress.stage = "analyzing the wrist view"
        context = observe_scene(sample)
        rows = list(hazards.values())
        if mapped is None and physical and not scan and not stationary and rows:
            mapped = MappedPath()
        if context["published"] is False:
            announce("Task map saved locally. Live relay unavailable.")
        check()
        summary = dict(mapper(frames), task_scene=context, observation_only=stationary)
        check()
        needed = (not stationary and not scan and not framing and director.steps < director.max_steps
                  and (summary.get("pending_change") or summary["status"] != "mapped"
                       or summary["tracked_features"] < 8))
        summary["viewpoint"] = choose_view(
            sample, project=scene.geometry.eye, clear=clear, previous=last_view,
            limit=director.max_counts, attempts=exploratory, needed=bool(needed))
        if framing:
            progress.stage = "inspecting the target edges and possible obstructions"
            # The extra contrast view belongs only to the one stationary
            # recheck. Never accept a flag from task text or a feed header.
            hint = depth.prepare(sample, scene.last, scene.rows)
            check()
            inspection = dict(sample, shadow_check=framing.recovery.reviewed, tip_hint=hint,
                              detail_center=detail_center if framing.recovery.reviewed else None,
                              tip_depth=tip_depth if framing.recovery.reviewed and hint else None)
            evidence = validate_evidence(inspector(goal, inspection, cancelled), sample)
            check()
            tip_depth = depth.measure(evidence, scene.geometry, scene.last, scene.rows)
            check()
            if "camera_range_mm" in tip_depth:
                announce(f"Tip · {tip_depth['status']} · camera ≈ {tip_depth['camera_range_mm']} mm "
                         f"· gripper model ≈ {tip_depth['gripper_box_distance_mm']} mm "
                         f"· pixel sensitivity {tip_depth['pixel_sensitivity_mm']} mm · clearance unknown")
            reason = framing.recovery.inspect(evidence, physical=physical, attended=attended_framing)
            if not reason and tip_depth["status"] == "conflict":
                reason = "The visible strand and prior geometry disagree. Holding position."
            if reason:
                guard.confirm()
                check()
                if physical and framing.recovery.may_recheck(evidence):
                    detail_center = evidence["tip"] or hint
                    announce("Holding to check the gap in shadow detail. No movement.")
                    current = arm.observe()
                    same_scene(sample, current)
                    if current["capture"] > sample["capture"]:
                        check()
                        continue
                announce(reason)
                return GoalResult("stopped", director.steps, reason)
            announce(f"Target {evidence['target']} · camera plan {framing.recovery.phase}")
            progress.stage = "checking alternative camera paths"
            summary["framing"] = framing.options(sample, assess, cancelled,
                                                  remaining=director.max_steps-director.steps,
                                                  physical=physical, practice_sweeps=practice_sweeps)
            summary["framing"]["tip_depth"] = tip_depth
            coverage = summary["framing"]["coverage"]
            if "relative_change_pct" in coverage:
                announce(f"Framing {coverage['trend']} · visible region "
                         f"{coverage['relative_change_pct']:+.1f}% vs previous · "
                         f"{coverage['matches']} matching features")
            options = summary["framing"]["options"]
            announce(f"Comparing {len(options)} camera options against {len(rows)} map points")
            check()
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
            if framing:
                prompt = (PRACTICE_INSTRUCTIONS if practice_sweeps else INSTRUCTIONS) + prompt
        if public_result:
            prompt = ("For done or stop, the reason will be public on GitHub. In one short sentence, "
                      "describe the visible result or what prevented completion. Omit personal "
                      "information, prior lessons, unrelated text, identifiers, links and telemetry.\n"
                      + prompt)
        check()
        if practice_sweeps and context["matched_now"]:
            announce(f"Practice stereo · {context['matched_now']} fresh matches · "
                     f"{context['point_count']} accumulated map points")
        else:
            announce(f"Deciding · {summary['status']} · {summary['tracked_features']} tracked features")
        progress.stage = "requesting a decision from the model"
        reply = model(prompt, sample["jpeg"], cancelled)
        progress.stage = "validating the proposed action"
        check()
        if isinstance(reply, dict) and (
                stationary and reply.get("action") in ("move", "view")
                or reply.get("action") == "view" and not summary["viewpoint"]):
            guard.confirm()
            check()
            reason = ("Observation only. Holding the current pose." if stationary else
                      "Missing a supported view within the remaining task limits. Holding position.")
            announce(reason)
            return GoalResult("stopped", director.steps, reason)
        if (framing and physical and isinstance(reply, dict)
                and reply.get("action") in ("move", "replan")):
            # A changed scene may invalidate the proposed angle before it is
            # accepted. Never catch a dispatch error, pose change or stop.
            check()
            now = arm.observe()
            try:
                same_scene(sample, now)
            except ViewChanged:
                if refreshed or now["capture"] <= sample["capture"]:
                    raise
                guard.confirm()
                check()
                refreshed = True
                announce("View changed. Discarding the proposal and inspecting again at rest.")
                # Do not mix patches, stereo references or model images across
                # the change. Retain obstacle vetoes and existing gap checks.
                depth = StrandDepth()
                tip_depth = detail_center = None
                frames.clear()
                scene.reference = None
                framing.reset_comparison()
                continue
        request = director.accept(reply)
        action = request["action"]
        announce(action.title() + " · " + request["reason"])
        if action == "stop":
            return GoalResult("stopped", director.steps, request["reason"])
        progress.stage = "rechecking the task authorization"
        guard.confirm()
        check()
        if action == "replan":
            framing.reconsider(sample, options)
            same_scene(sample, arm.observe())
            check()
            continue
        if action == "done":
            if framing and evidence["target"] != "full":
                reason = "The wrist inspection could not verify the whole subject in frame."
                announce(reason)
                return GoalResult("stopped", director.steps, reason)
            if physical:
                progress.stage = "verifying the final scene"
                same_scene(sample, arm.observe())
            return GoalResult("done", director.steps, request["reason"])
        # A mapped fixed-jaw path is checked again inside Stream.move on the
        # precise pair being sent. Ordinary manipulation keeps its own screen.
        use_map = physical and mapped is not None and not request["delta"][5]
        if screen and not use_map:
            progress.stage = "checking the proposed path for collisions"
            screen(arm.observe(), request["delta"])
        check()
        if action == "view":
            exploratory += 1
            last_view = scene.last.eye
        progress.stage = "attempting a movement and checking controller feedback"
        if use_map:
            feedback = arm.move(sample, request["delta"], cancelled, verify_path=verify_path)
        else:
            progress.attempted += 1
            feedback = arm.move(sample, request["delta"], cancelled)
        check()
        departure = getattr(arm, "departure", None)
        if departure and departure["capture"] > sample["capture"]:
            observe_scene(departure)
            frames.append(departure)
        lesson = director.feedback(feedback)
        progress.confirmed += 1
        progress.stage = "recording the movement feedback locally"
        observe_scene(feedback)
        if framing:
            framing.moved(next(o for o in options if o["delta"] == request["delta"]))
            refreshed = False
        if memory:
            temp = memory.with_suffix(".new")
            temp.write_text(json.dumps(director.lessons))
            temp.replace(memory)
        announce(lesson)
        check()
