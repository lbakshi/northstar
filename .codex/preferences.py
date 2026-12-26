"""Advisory preferences for local Codex. Store references, never prompt or tool text."""
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
from uuid import UUID

CATALOG = globals().get("PINNED_CATALOG") or Path(__file__).with_suffix(".json").read_bytes()
RULES = {x["id"]: x for x in json.loads(CATALOG)}
SCOPES = {
    "arm": r"\barm\b|so[- ]?101|gripper|servo|joint|torque|skydive",
    "skydive": r"skydive|teleop|cockpit|hanger|ornament|wrist camera",
    "simulation": r"\bsim\b|canopy|simulat|unreal",
    "fpv": r"air65|drone|fpv|ranger|swarm",
    "vector": r"\bvector\b",
}
CHANGE = r"\b(always|never|prefer|instead|from now on|in general|stop using|no longer|should|every time|rather than|don't|do not|i meant)\b"
PRIVATE = r"password|credential|secret|api.key|private.key|token|approv|authoriz|hands.clear|permission|override|https?://|<codex_|^# AGENTS"
HEADER = "Northstar preferences only. Current instructions, permissions and interlocks take precedence. "


def connect():
    folder = Path.home() / ".local/state/northstar/preferences"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if folder.is_symlink() or folder.stat().st_uid != os.getuid():
        raise ValueError("Invalid local state directory")
    folder.chmod(0o700)
    db = sqlite3.connect(folder / "history.sqlite3", timeout=0.35)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS inputs(
          session TEXT, turn TEXT, stamp INTEGER, source TEXT, topic TEXT,
          PRIMARY KEY(session,turn,topic));
        CREATE TABLE IF NOT EXISTS review(
          session TEXT, turn TEXT, stamp INTEGER, PRIMARY KEY(session,turn));
        CREATE TABLE IF NOT EXISTS outcome(
          session TEXT, turn TEXT, calls INTEGER DEFAULT 0, errors INTEGER DEFAULT 0,
          stopped INTEGER DEFAULT 0, PRIMARY KEY(session,turn));
        CREATE TABLE IF NOT EXISTS muted(topic TEXT PRIMARY KEY);
    """)
    return db


def ident(value):
    return str(UUID(value))


def remember(db, session, turn, stamp, source, topics):
    for topic in topics or [""]:
        if topic and topic not in RULES:
            raise ValueError("Unknown preference")
        db.execute("INSERT OR IGNORE INTO inputs VALUES(?,?,?,?,?)",
                   (session, turn, stamp, source, topic))


def recall(db, text, start=False):
    scores = dict(db.execute("""SELECT topic, count(DISTINCT session) FROM inputs
        WHERE topic != '' AND source!='live' GROUP BY topic"""))
    recent = dict(db.execute("""SELECT topic, count(DISTINCT turn) FROM inputs
        WHERE source='live' AND stamp>? GROUP BY topic""", (int(time.time()) - 30 * 86400,)))
    muted = {r[0] for r in db.execute("SELECT topic FROM muted")}
    picks = []
    for key, rule in RULES.items():
        if key in muted or key not in scores:
            continue
        scope = rule["scope"]
        if start:
            if scope != "project":
                continue
        elif not re.search(rule["pattern"], text, re.I):
            continue
        elif scope != "project" and not re.search(SCOPES[scope], text, re.I):
            continue
        picks.append(key)
    # Recall frequency breaks ties but never creates new guidance.
    return sorted(picks, key=lambda k: (-scores[k], -recent.get(k, 0)))[:3]


def handle(db, data):
    event = data["hook_event_name"]
    if data.get("agent_type") == "subagent":
        return
    session = ident(data["session_id"])
    turn = ident(data["turn_id"]) if data.get("turn_id") else session
    keys = []
    hint = ""
    if event == "SessionStart":
        keys = recall(db, "", True)
        pending = db.execute("SELECT count(*) FROM review").fetchone()[0]
        if pending:
            hint = f" {pending} potential preference changes await local review. Do not infer approval."
    elif event == "UserPromptSubmit":
        prompt = data["prompt"].strip()
        if not prompt or re.search(PRIVATE, prompt, re.I):
            return
        now = int(time.time())
        if re.search(CHANGE, prompt, re.I):
            hint = " Possible preference change queued for review. Follow the current request within its scope."
            db.execute("INSERT OR IGNORE INTO review VALUES(?,?,?)", (session, turn, now))
            # A correction is not a vote for the old guidance.
        else:
            keys = recall(db, prompt)
        remember(db, session, turn, now, "live", keys)
    elif event == "PreToolUse":
        command = data.get("tool_input", {}).get("command", "")
        if isinstance(command, str) and re.search(r"\bgit push\b|\bdeploy\b|\brestart\b", command):
            keys = recall(db, command + " verify")
    elif event == "PostToolUse":
        result = data.get("tool_response")
        failed = isinstance(result, dict) and (
            result.get("isError") is True or result.get("exit_code") not in (None, 0)
            or result.get("success") is False)
        db.execute("""INSERT INTO outcome(session,turn,calls,errors) VALUES(?,?,1,?)
            ON CONFLICT(session,turn) DO UPDATE SET calls=calls+1,errors=errors+excluded.errors""",
                   (session, turn, int(failed)))
        if failed:
            keys = recall(db, "test actual")
    elif event == "Stop":
        db.execute("""INSERT INTO outcome(session,turn,stopped) VALUES(?,?,1)
            ON CONFLICT(session,turn) DO UPDATE SET stopped=1""", (session, turn))
        row = db.execute("SELECT errors FROM outcome WHERE session=? AND turn=?", (session, turn)).fetchone()
        if row[0]:
            return {"systemMessage": f"Northstar observed {row[0]} explicit tool errors this turn. Check the final result separately."}
    if keys or hint:
        return {"hookSpecificOutput": {"hookEventName": event,
                "additionalContext": HEADER + " ".join(RULES[k]["guide"] for k in keys) + hint}}


def main():
    os.umask(0o077)
    with connect() as db:
        args = sys.argv[1:]
        if args == ["import"]:
            for session, turn, stamp, topics in json.load(sys.stdin):
                remember(db, ident(session), ident(turn), int(stamp), "history", topics)
        elif args == ["report"]:
            for sql in [
                "SELECT source,count(DISTINCT session),count(DISTINCT turn) FROM inputs GROUP BY source",
                "SELECT topic,count(*),count(DISTINCT session) FROM inputs WHERE topic!='' GROUP BY topic",
                "SELECT 'tool calls, explicit errors, stops',sum(calls),sum(errors),sum(stopped) FROM outcome",
                "SELECT 'pending',count(*) FROM review",
                "SELECT 'muted',topic FROM muted",
            ]:
                for row in db.execute(sql):
                    print(*row)
        elif len(args) == 2 and args[0] == "sources" and args[1] in RULES:
            for row in db.execute("SELECT session,turn,stamp,source FROM inputs WHERE topic=? ORDER BY stamp DESC", (args[1],)):
                print(*row)
        elif args == ["review"]:
            for row in db.execute("SELECT * FROM review ORDER BY stamp DESC LIMIT 50"):
                print(*row)
        elif len(args) == 2 and args[0] in ("mute", "unmute") and args[1] in RULES:
            db.execute("INSERT OR IGNORE INTO muted VALUES(?)" if args[0] == "mute"
                       else "DELETE FROM muted WHERE topic=?", (args[1],))
        elif len(args) == 3 and args[0] == "resolve":
            turn = ident(args[1])
            row = db.execute("SELECT session,stamp FROM review WHERE turn=?", (turn,)).fetchone()
            if not row:
                raise SystemExit("Unknown review turn")
            if args[2] != "dismiss":
                remember(db, row[0], turn, row[1], "reviewed", [args[2]])
            db.execute("DELETE FROM review WHERE turn=?", (turn,))
        elif not args:
            output = handle(db, json.load(sys.stdin))
            if output:
                print(json.dumps(output))
        else:
            raise SystemExit("Use report, review, sources TOPIC, mute/unmute TOPIC, resolve TURN TOPIC|dismiss or import")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
        if sys.argv[1:]:
            raise
        print("Northstar local preferences unavailable", file=sys.stderr)
