"""Explicit transfer of validated environment archives through a private Git repo.

The caller supplies a dedicated checkout. This module never changes Northstar.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess


_GITHUB = re.compile(
    r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
    r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?\Z"
)
_VERSION = re.compile(r"[0-9a-f]{64}\Z")


def _run(argv, checkout, *, timeout=60):
    try:
        return subprocess.run(argv, cwd=checkout, capture_output=True, text=True,
                              check=True, timeout=timeout).stdout.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("Private environment repository operation failed") from exc


def _git(checkout, *args):
    return _run(["git", *args], checkout)


def _privacy(checkout):
    """Check the effective fetch and push target with GitHub immediately before use."""
    origin = _git(checkout, "remote", "get-url", "origin")
    if _git(checkout, "remote", "get-url", "--push", "origin") != origin:
        raise ValueError("Different environment push target")
    match = _GITHUB.fullmatch(origin)
    if not match or match[1].lower() == "lbakshi/northstar":
        raise ValueError("Environment origin must be a dedicated GitHub repository")
    slug = match[1]
    try:
        info = json.loads(_run(["gh", "api", "--hostname", "github.com",
                               "repos/" + slug], checkout, timeout=15))
    except (ValueError, TypeError) as exc:
        raise ValueError("Cannot verify environment repository privacy") from exc
    branch = info.get("default_branch") if type(info) is dict else None
    if (type(info) is not dict or info.get("private") is not True
            or info.get("visibility") != "private"
            or type(info.get("full_name")) is not str
            or info["full_name"].lower() != slug.lower()
            or type(branch) is not str or not re.fullmatch(r"[A-Za-z0-9._/-]+", branch)):
        raise ValueError("Environment repository is not verified private")
    return origin, branch


def _scope(library):
    identity = json.dumps(library.identity, sort_keys=True, separators=(",", ":"),
                          allow_nan=False).encode()
    return "scenes/" + hashlib.sha256(identity).hexdigest()[:32]


def _files(checkout, scope):
    root = checkout / "scenes"
    folder = checkout / scope
    for path in (root, folder):
        if path.is_symlink():
            raise ValueError("Environment directory is a symlink")
        if path.exists() and not path.is_dir():
            raise ValueError("Invalid environment directory")
    if not folder.exists():
        return {}
    files = {}
    for child in folder.iterdir():
        if child.is_symlink() or not child.is_file() or not child.name.endswith(".z"):
            raise ValueError("Unexpected environment repository entry")
        version = child.name[:-2]
        if not _VERSION.fullmatch(version):
            raise ValueError("Invalid environment archive name")
        if child.stat().st_size > 1_000_000:
            raise ValueError("Environment archive too large")
        files[version] = child.read_bytes()
    return files


def _outgoing(checkout, base, scope, library):
    """Refuse unrelated commits, deletions, mode changes and unvalidated archives."""
    # A net diff can hide a private file added and removed in earlier commits.
    # Only the final archive blobs may appear anywhere in outgoing history.
    for commit in _git(checkout, "rev-list", f"{base}..HEAD").splitlines():
        changes = _git(checkout, "diff-tree", "-r", "--no-commit-id", "--raw",
                       "--no-abbrev", "-z", "--root", commit).rstrip("\0")
        entries = changes.split("\0") if changes else []
        if len(entries) % 2:
            raise ValueError("Unexpected outgoing history")
        for line, name in zip(entries[::2], entries[1::2]):
            _, mode, _, blob, status = line.split()
            if (mode != "100644" or status != "A" or not name.startswith(scope + "/")
                    or not _VERSION.fullmatch(name[len(scope)+1:-2]) or not name.endswith(".z")
                    or _git(checkout, "rev-parse", "HEAD:" + name) != blob):
                raise ValueError("Unrelated or mutable outgoing history")
    changed = _git(checkout, "diff", "--name-status", "-z", base, "HEAD")
    fields = changed.split("\0") if changed else []
    if fields and fields[-1] == "":
        fields.pop()
    if len(fields) % 2:
        raise ValueError("Unexpected outgoing changes")
    files = _files(checkout, scope)
    for status, path in zip(fields[::2], fields[1::2]):
        if status != "A" or not path.startswith(scope + "/"):
            raise ValueError("Unrelated or mutable outgoing commit")
        version = path[len(scope) + 1:-2] if path.endswith(".z") else ""
        if version not in files:
            raise ValueError("Invalid outgoing environment archive")
        library.ingest(version, files[version])
    return len(fields) // 2


def sync(library, checkout: Path):
    """Exchange immutable versions, merge concurrent heads, then push normally.

    Only the library's validated compressed bytes enter the dedicated checkout.
    A failed privacy check or unrelated local edit stops before publication.
    """
    checkout = Path(checkout).resolve(strict=True)
    if not checkout.is_dir() or not (checkout / ".git").exists():
        raise ValueError("Expected an existing dedicated Git checkout")
    if Path(_git(checkout, "rev-parse", "--show-toplevel")).resolve() != checkout:
        raise ValueError("Expected the environment checkout root")
    origin, branch = _privacy(checkout)
    if _git(checkout, "branch", "--show-current") != branch:
        raise ValueError("Environment checkout must track its default branch")
    if _git(checkout, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("Environment checkout has local edits")
    scope = _scope(library)
    local = library.export()
    for version, data in local.items():
        if not _VERSION.fullmatch(version) or type(data) is not bytes:
            raise ValueError("Invalid local environment archive")
        library.ingest(version, data)
    _git(checkout, "fetch", "origin", branch)
    # A previous offline sync may have created local commits. Preserve them.
    common = _git(checkout, "merge-base", "HEAD", f"origin/{branch}")
    _outgoing(checkout, common, scope, library)
    _git(checkout, "merge", "--no-edit", f"origin/{branch}")
    remote = _files(checkout, scope)
    for version, data in remote.items():
        library.ingest(version, data)
    folder = checkout / scope
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    added = []
    for version, data in local.items():
        path = folder / (version + ".z")
        if path.exists() or path.is_symlink():
            if path.is_symlink() or path.read_bytes() != data:
                raise ValueError("Conflicting immutable environment archive")
            continue
        with path.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        added.append(str(path.relative_to(checkout)))
    if added:
        _git(checkout, "add", "--", *added)
        _git(checkout, "commit", "-m", "Sync private environment versions", "--", *added)
    outgoing = _outgoing(checkout, f"origin/{branch}", scope, library)
    if outgoing:
        # Verify both the effective URL and GitHub privacy again before push.
        if _privacy(checkout) != (origin, branch):
            raise ValueError("Environment target changed before push")
        _git(checkout, "push", origin, f"HEAD:{branch}")
    return {"imported": sum(version not in local for version in remote),
            "exported": outgoing}
