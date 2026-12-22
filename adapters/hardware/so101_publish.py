"""Publish paired SO-101 notes without staging anything in the operator's checkout."""

import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


BRANCH = "codex/so101-training"
REF = "refs/heads/" + BRANCH
TRACKING = "refs/remotes/origin/" + BRANCH
DESTINATIONS = {
    prefix + "lbakshi/northstar" + suffix
    for prefix in ("https://github.com/", "git@github.com:", "ssh://git@github.com/")
    for suffix in ("", ".git")
}
LEDGER = "ledger.md"
PLAYBOOK = "docs/SO101-Practice-Playbook.md"
SECTION = "## Physical session lessons"


class Pending(RuntimeError):
    """The session remains on this Mac for a later retry."""


class RemoteAdvanced(Pending):
    """A fresh remote base is available for rebuilding the paired commit."""


def git(root, *args):
    # No interactive credentials or Git subprocess diagnostics in public records.
    env = {k: v for k, v in os.environ.items() if k not in (
        "GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES")}
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never",
               GIT_SSH_COMMAND="ssh -o BatchMode=yes", GIT_ASKPASS="/usr/bin/false")
    try:
        result = subprocess.run(["git", *args], cwd=root, env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=45, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Pending(f"Git {args[0]} failed. Check connectivity and repository access.") from exc
    return result.stdout.decode("utf-8").rstrip("\n")


def destination(root):
    if (git(root, "branch", "--show-current") != BRANCH
            or git(root, "rev-parse", "--symbolic-full-name", "@{upstream}") != TRACKING):
        raise Pending(f"Use {BRANCH} tracking origin/{BRANCH} on this Mac.")
    fetch = git(root, "remote", "get-url", "--all", "origin")
    push = git(root, "remote", "get-url", "--push", "--all", "origin")
    if fetch not in DESTINATIONS or push != fetch:
        raise Pending("Check the Northstar origin and push URL before syncing.")
    return push


def fetch_head(root):
    git(root, "fetch", "--no-tags", "origin", f"{REF}:{TRACKING}")
    return git(root, "rev-parse", "--verify", TRACKING)


def append_pair(directory, pair):
    """Refuse partial, duplicated or conflicting records on the remote branch."""
    found = []
    for filename in (LEDGER, PLAYBOOK):
        path = directory / filename
        content = path.read_text(encoding="utf-8")
        entry = pair[filename]
        anchor = entry.splitlines()[0]
        if anchor in content:
            if content.count(anchor) != 1 or entry not in content:
                raise Pending("A previous entry differs. Reconcile the session on the training branch.")
            found.append(True)
            continue
        if filename == PLAYBOOK:
            if content.splitlines().count(SECTION) != 1:
                raise Pending("The playbook needs a unique physical session section.")
            # Preserve any later sections added by other contributors.
            start = content.index("\n" + SECTION + "\n") + len(SECTION) + 2
            end = content.find("\n## ", start)
            if end >= 0:
                content = content[:end].rstrip("\n") + "\n\n" + entry + "\n" + content[end:]
            else:
                content = content.rstrip("\n") + "\n\n" + entry + "\n"
        else:
            content = content.rstrip("\n") + "\n\n" + entry + "\n"
        path.write_text(content, encoding="utf-8")
        found.append(False)
    if found[0] != found[1]:
        raise Pending("Only one document contains this session. Reconcile both before retrying.")
    return not found[0]


def publish(root, pairs):
    """Build from the latest published commit, never an operator's local history."""
    url = destination(root)
    base = fetch_head(root)
    with TemporaryDirectory(prefix="so101-lessons-") as tmp:
        repo = Path(tmp)
        # A local shared clone borrows Git objects, with a separate checkout and index.
        git(root, "clone", "--quiet", "--shared", "--no-checkout", "--local", str(root), str(repo))
        git(repo, "checkout", "--quiet", "--detach", base)
        if any((repo / name).resolve() != repo.resolve() / name
               or not (repo / name).is_file() for name in (LEDGER, PLAYBOOK)):
            raise Pending("Expected regular ledger and playbook files.")
        count = sum(append_pair(repo, pair) for pair in pairs)
        tip = base
        if count:
            git(repo, "add", "--", LEDGER, PLAYBOOK)
            git(repo, "diff", "--cached", "--check")
            if set(git(repo, "diff", "--cached", "--name-only").splitlines()) != {LEDGER, PLAYBOOK}:
                raise Pending("Unexpected staged files in the lesson commit.")
            for field in ("user.name", "user.email"):
                git(repo, "config", "--local", field, git(root, "config", "--get", field))
            git(repo, "commit", "-m", "Record Astra physical SO-101 training evidence",
                "-m", f"Pair {count} physical session update(s) with their playbook lessons.",
                "--only", "--", LEDGER, PLAYBOOK)
            tip = git(repo, "rev-parse", "HEAD")
            if (git(repo, "rev-parse", "HEAD^") != base
                    or set(git(repo, "diff", "--name-only", base, tip).splitlines()) != {LEDGER, PLAYBOOK}):
                raise Pending("Unexpected commit ancestry or paths.")
            # A competing push must win without any force, merge or rewrite.
            try:
                git(repo, "push", "--no-follow-tags", url, f"{tip}:{REF}")
            except Pending as exc:
                if fetch_head(root) != base:
                    raise RemoteAdvanced("Another update reached the branch during publication.") from exc
                raise
            remote = fetch_head(root)
            git(root, "merge-base", "--is-ancestor", tip, remote)
    # A dirty or divergent operator checkout can pull later. The remote is verified.
    try:
        if (destination(root) == url and not git(root, "status", "--porcelain")
                and git(root, "rev-parse", "HEAD") != tip):
            git(root, "merge", "--ff-only", tip)
        current = git(root, "rev-parse", "HEAD") == tip
    except Pending:
        current = False
    return {"commit": tip, "checkout_current": current}
