"""Public GitHub outcomes from this session only."""

import re
import subprocess


def public_detail(detail, fallback):
    # Model text is untrusted. Fall back to a fixed outcome for links, mentions,
    # markup, control characters or apparent secrets.
    if (not detail.isprintable() or not re.fullmatch(r"""[\w .,!?()"'’“”–—-]+""", detail)
            or re.search(r"\w\.[a-z]|\w{32,}|\b(password|token|secret|api key)\b", detail, re.I)):
        return fallback
    return detail


def actions(moves, slow_scan):
    if not moves:
        return "I checked the wrist camera view without moving the arm."
    if slow_scan:
        return "I made one slow base turn and checked the new wrist view and joint feedback."
    if moves == 1:
        return "I sent one movement command and checked the new wrist view and joint feedback."
    return (f"I sent {moves} movement commands and checked the wrist view "
            "and joint feedback after each.")


def completion_comment(result, *, slow_scan):
    """Summarize this run only. Never send progress logs or prior lessons to GitHub."""
    action = actions(result.moves, slow_scan)
    detail = public_detail(result.reason, "I judged the goal complete from the final wrist view.")
    return f"**Astra completed this task.**\n\n{action}\n\n**Outcome**\n\n{detail}"


def incomplete_comment(outcome, reason, action):
    heading = "Astra stopped this task." if outcome == "stopped" else "Astra failed to complete this task."
    return f"**{heading}**\n\n{reason}\n\n**What I tried**\n\n{action}"


def stop_comment(result, *, slow_scan):
    reason = public_detail(result.reason, "I could not verify a safe way to complete the goal.")
    return incomplete_comment("stopped", reason, actions(result.moves, slow_scan))


def failure_reason(error):
    """Translate recognized local checks. Never publish exception text or tracebacks."""
    known = {
        "Arm changed during planning": "The arm position changed during planning.",
        "View changed during planning": "The camera view changed during planning.",
        "Need verified idle hold and event feedback": "I could not verify that the arm was holding still.",
        "Stale or unpaired wrist observation": "The wrist image and arm feedback were stale or out of sync.",
        "Nominal table or self collision": "The planned path failed the collision check.",
        "Mapped path veto before movement": "The updated pose or mapped obstacles ruled out the path.",
        "Strand direction veto before movement": "The latest pose ruled out retreat from the obstruction.",
        "Measured framing travel exceeds limits": "The camera move exceeded the measured travel limit.",
        "Framing start exceeds controller tracking limits": "The arm was too far from its hold targets.",
        "Missing stable paired observations": "I could not verify a stable wrist view and pose.",
        "Choose an offered fixed-jaw camera movement": "The suggested camera movement was outside the checked options.",
        "Move budget exhausted": "The task reached its movement limit.",
        "Move exceeds count or observed travel bounds": "The proposed move exceeded a travel limit.",
        "Interrupted Skydive stream": "The controller feedback stream was interrupted.",
        "Skydive command refused or not paired": "The controller refused the command or its receipt did not match.",
        "Temperature needs review": "A motor temperature was outside the allowed range.",
        "Controller intervention during task": "The controller reported an intervention during the task.",
        "Wrong device, missing drive feedback, stop or fault": "The controller could not confirm a ready arm.",
        "Slow scan unavailable on this controller": "The controller did not support the requested slow scan.",
        "Missing Skydive command receipt": "The controller did not confirm receipt of the command.",
        "No confirmed settling": "I could not confirm that the arm settled in time.",
        "Unexpected settled target": "The arm feedback did not match the requested target.",
        "Codex decision unavailable. Check codex login status and quota.": "The model was unavailable.",
        "Stop unconfirmed. Use the independent bench stop now.": "I could not confirm the stop request.",
        "Stop sent, hold unconfirmed. Check the arm at the bench now.": "I could not verify the arm stopped.",
    }
    if len(error.args) == 1 and isinstance(error.args[0], str):
        message = error.args[0]
        if message == "Interrupted Skydive stream" and isinstance(error.__cause__, ValueError):
            # The reader wraps device faults. Keep unknown causes private.
            cause = error.__cause__.args
            if len(cause) == 1 and isinstance(cause[0], str) and cause[0] in known:
                return known[cause[0]]
        if message in known:
            return known[message]
        if message.startswith("No fresh wrist frame within "):
            return "A fresh wrist image did not arrive in time."
    if isinstance(error, (TimeoutError, subprocess.TimeoutExpired)):
        return "The operation timed out."
    if isinstance(error, ConnectionError):
        return "The connection failed."
    if isinstance(error, ValueError):
        return "The input failed validation."
    return "An unexpected error interrupted the task."


def interruption_report(error, progress, *, slow_scan, operator_stop=False):
    outcome = "failed"
    if isinstance(error, KeyboardInterrupt) or (operator_stop and isinstance(error, InterruptedError)):
        outcome, reason = "stopped", "The operator interrupted the session."
    elif isinstance(error, InterruptedError):
        if progress.interruption:
            reason = progress.interruption
        else:
            outcome, reason = "stopped", "The session was cancelled or its authorization expired."
    else:
        reason = failure_reason(error)

    tried = []
    if progress.confirmed:
        tried.append(actions(progress.confirmed, slow_scan))
    if progress.attempted > progress.confirmed:
        move = "a slow base turn" if slow_scan else "a movement"
        tried.append(f"I attempted {move} but could not confirm its outcome.")
    else:
        tried.append(f"I was {progress.stage}.")
        if not progress.confirmed:
            tried.append("I did not attempt to move the arm.")
    return outcome, incomplete_comment(outcome, reason, " ".join(tried))
