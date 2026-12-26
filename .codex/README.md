# Northstar preferences

These optional local [Codex hooks](https://developers.openai.com/codex/hooks/) recall reviewed project guidance. They grant no permissions, issue no device commands and make no network requests. They do not change controller interlocks. Current user instructions take precedence over historical preferences within the applicable rules.

On a new machine review the script, catalog and generated commands before trusting the five project entries individually in Codex's hooks menu. No historical references ship with the repo. A fresh installation starts with no active topics. Run commands below from the repository root.

## How a preference changes

1. SessionStart recalls up to three general preferences. UserPromptSubmit matches topic and project area, ranks by distinct historical or reviewed sessions, then uses matching turns in the last 30 days to break ties. This is a measure of support, not statistical confidence. Only reviewed catalog text enters guidance.
2. Explicit preference language such as “from now on” queues a turn reference for review instead of reinforcing a possible conflict. The detector uses English patterns, so it can miss corrections or flag ordinary requests. Certain sensitive and approval-related prompts skip indexing. No prompt is stored verbatim.
3. Ask Codex to review pending Northstar preferences. Run `python3 -I .codex/preferences.py review` and consult the corresponding original user messages in those project threads. Review scope and newer corrections. Never derive ongoing authorization from past approvals. Use `resolve TURN TOPIC` to associate a reviewed turn with a catalog ID or `resolve TURN dismiss` for a transient request. A new topic requires a reviewed catalog change. Use `mute TOPIC` to retire outdated guidance locally and `unmute TOPIC` to restore it. Prior evidence is preserved.
4. PreToolUse gives reminders for matching shell and patch commands. PostToolUse counts calls and explicit structured errors. Browser piloting bypasses both to avoid adding latency. Stop records the turn boundary and reports detected errors. Neither tool success nor a turn ending proves the task succeeded. Compare outcomes with subsequent user feedback and the project ledger.

## Local data

`python3 -I .codex/preferences.py report` shows source counts, topic matches and session counts, explicit error totals and pending reviews. `python3 -I .codex/preferences.py sources TOPIC` lists local references. History sources use original message IDs. Live sources use turn IDs. Historical session count and message count include messages without preference evidence. Counts across topics can overlap.

The private SQLite file is under `~/.local/state/northstar/preferences/` on this Mac. It is shared by Northstar worktrees under this OS account. It contains IDs, timestamps, topic associations, review state, mute settings and counters. It does not contain prompts, transcripts or tool output. It persists until removed. Do not commit or share it.

For a backfill, review only user messages in the relevant project, including archived threads. Pipe a JSON array of rows to `python3 -I .codex/preferences.py import`. Each row is [thread UUID, message UUID, Unix seconds, array of reviewed topic IDs]. Use an empty array for messages without evidence. Imports are idempotent. Never include raw messages in the input file or command line.

## Verification

Run `python3 -B .codex/check_preferences.py` for disposable local tests. After reviewing changes to the code or catalog, regenerate hooks with `python3 .codex/pin.py`. Each handler checks the digest of the code and catalog before executing the checked bytes. Review the new project entries in Codex again. Disabling an entry in the hooks menu stops that event. No external service or background watcher is required.
