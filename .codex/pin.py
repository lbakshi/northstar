"""Regenerate the trusted command after reviewing code and catalog changes."""
from hashlib import sha256
import json
from pathlib import Path
import shlex

root = Path(__file__).resolve().parent
code = (root / "preferences.py").read_bytes()
catalog = (root / "preferences.json").read_bytes()
digest = sha256(code + bytes(1) + catalog).hexdigest()
loader = (
    "import hashlib,pathlib,sys; "
    "p=pathlib.Path(sys.argv.pop()); "
    "c=(p/'preferences.py').read_bytes(); d=(p/'preferences.json').read_bytes(); "
    f"hashlib.sha256(c+b'\\x00'+d).hexdigest()=='{digest}' or sys.exit('Review Northstar hook changes'); "
    "exec(c,dict(__name__='__main__',PINNED_CATALOG=d))"
)
command = 'python3 -I -c ' + shlex.quote(loader.replace("'", '"')) + ' "$(git rev-parse --show-toplevel)/.codex"'
events = ["SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop"]
handler = {"type": "command", "command": command, "timeout": 3}
config = {"hooks": {event: [{"hooks": [handler]}] for event in events}}
for event in ("PreToolUse", "PostToolUse"):
    config["hooks"][event][0]["matcher"] = "^(Bash|apply_patch)$"
(root / "hooks.json").write_text(json.dumps(config, indent=2) + "\n")
