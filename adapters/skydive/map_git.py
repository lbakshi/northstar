"""Isolated, append-only Git transport for encrypted SO-101 map archives.

The caller owns encryption, plaintext validation, reconciliation, and retries.
This module never opens the application's source checkout.
"""

import base64
import os
from pathlib import Path
import re
import subprocess
import tempfile


ORIGIN = "https://github.com/lbakshi/northstar.git"
PREFIX = "databases/so101-maps/v1/"
MAX_BLOB = 1_400_000
_NAME = re.compile(r"(?:library|[0-9a-f]{64}/[0-9a-f]{64})\.fernet\Z")
_OID = re.compile(r"[0-9a-f]{40,64}\Z")
_TOKEN = re.compile(rb"[A-Za-z0-9_-]+={0,2}\Z")


def _validate(name: str, value: bytes) -> None:
    if not isinstance(name, str) or _NAME.fullmatch(name) is None:
        raise ValueError("invalid encrypted map filename")
    if not isinstance(value, bytes) or len(value) > MAX_BLOB or _TOKEN.fullmatch(value) is None:
        raise ValueError("invalid encrypted map blob")
    try:
        raw = base64.b64decode(value, altchars=b"-_", validate=True)
    except (ValueError, base64.binascii.Error) as exc:
        raise ValueError("invalid Fernet token encoding") from exc
    # Fernet: version, timestamp, IV, padded AES-CBC ciphertext, HMAC.
    if (len(raw) < 73 or raw[0] != 0x80 or (len(raw) - 57) % 16
            or base64.urlsafe_b64encode(raw) != value):
        raise ValueError("invalid Fernet token structure")


class MapGit:
    """A persistent private bare cache for one encrypted map exchange."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.repo = self.root / "map-git.git"
        self.base_oid: str | None = None
        self._fetched: dict[str, bytes] | None = None

    def _git(self, *args: str, input: bytes | None = None, index: Path | None = None) -> bytes:
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env.update(GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="/usr/bin/false",
                   SSH_ASKPASS="/usr/bin/false", SSH_ASKPASS_REQUIRE="never",
                   GCM_INTERACTIVE="never", GIT_AUTHOR_NAME="Astra Map",
                   GIT_AUTHOR_EMAIL="map@localhost", GIT_COMMITTER_NAME="Astra Map",
                   GIT_COMMITTER_EMAIL="map@localhost")
        if index is not None:
            env["GIT_INDEX_FILE"] = str(index)
        try:
            return subprocess.run(
                ("git", "--git-dir", str(self.repo), *args),
                input=input, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                check=True, env=env, timeout=60,
            ).stdout
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise RuntimeError("encrypted map Git operation failed") from exc

    def _prepare(self) -> None:
        if self.root.is_symlink() or self.repo.is_symlink():
            raise RuntimeError("encrypted map Git cache cannot be a symlink")
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not self.repo.exists():
            self._git("init", "--bare", "-q")
        elif not self.repo.is_dir():
            raise RuntimeError("encrypted map Git cache is invalid")

    def fetch(self) -> dict[str, bytes]:
        """Fetch main and return only validated encrypted map files."""
        self._prepare()
        self.base_oid = None
        self._fetched = None
        # Only the initial snapshot is shallow. Later fetches need the
        # intervening parents to check that the tracked tip advances.
        tracking = "refs/remotes/origin/main"
        depth = [] if self._git("for-each-ref", "--format=%(objectname)", tracking) else ["--depth=1"]
        self._git("fetch", "--no-tags", "--no-recurse-submodules", *depth,
                  ORIGIN, "refs/heads/main:" + tracking)
        oid = self._git("rev-parse", "FETCH_HEAD").decode("ascii").strip()
        if _OID.fullmatch(oid) is None:
            raise RuntimeError("invalid fetched map commit")
        entries = self._git("ls-tree", "-rz", oid, "--", PREFIX[:-1])
        files: dict[str, bytes] = {}
        for entry in entries.split(b"\0"):
            if not entry:
                continue
            try:
                header, path = entry.split(b"\t", 1)
                mode, kind, blob_oid = header.split(b" ")
                full_path = path.decode("ascii")
                name = full_path.removeprefix(PREFIX)
                if (not full_path.startswith(PREFIX) or mode != b"100644"
                        or kind != b"blob" or _OID.fullmatch(blob_oid.decode("ascii")) is None):
                    raise ValueError
                size = int(self._git("cat-file", "-s", blob_oid.decode("ascii")))
                if size > MAX_BLOB:
                    raise ValueError
                value = self._git("cat-file", "blob", blob_oid.decode("ascii"))
                _validate(name, value)
            except (UnicodeError, ValueError) as exc:
                raise RuntimeError("invalid encrypted map tree") from exc
            if name in files:
                raise RuntimeError("duplicate encrypted map entry")
            files[name] = value
        self.base_oid = oid
        self._fetched = files
        return dict(files)

    def add(self, files: dict[str, bytes]) -> None:
        """Publish one batch of new encrypted blobs over the last fetched main."""
        if self.base_oid is None or self._fetched is None:
            raise RuntimeError("fetch encrypted maps before publishing")
        if not isinstance(files, dict):
            raise ValueError("invalid encrypted map batch")
        if not files:
            return
        for name, value in files.items():
            _validate(name, value)
            if name in self._fetched:
                raise ValueError("encrypted map entry already exists")
        fd, index_name = tempfile.mkstemp(prefix="map-index-", dir=self.root)
        os.close(fd)
        index = Path(index_name)
        index.unlink()
        try:
            self._git("read-tree", self.base_oid, index=index)
            for name, value in sorted(files.items()):
                blob_oid = self._git("hash-object", "-w", "--stdin", input=value).decode("ascii").strip()
                if _OID.fullmatch(blob_oid) is None:
                    raise RuntimeError("invalid encrypted map blob ID")
                self._git("update-index", "--add", "--cacheinfo", "100644", blob_oid,
                          PREFIX + name, index=index)
            tree = self._git("write-tree", index=index).decode("ascii").strip()
            commit = self._git("commit-tree", tree, "-p", self.base_oid,
                               input=b"Add encrypted map archives\n").decode("ascii").strip()
            if _OID.fullmatch(commit) is None:
                raise RuntimeError("invalid encrypted map commit ID")
            changed = self._git("diff-tree", "--no-commit-id", "--name-status", "-r",
                                "--no-renames", self.base_oid, commit).splitlines()
            expected = {b"A\t" + (PREFIX + name).encode("ascii") for name in files}
            if set(changed) != expected or len(changed) != len(expected):
                raise RuntimeError("encrypted map commit changed unexpected paths")
            self._git("push", "--porcelain", "--no-recurse-submodules", ORIGIN,
                      f"{commit}:refs/heads/main")
        finally:
            index.unlink(missing_ok=True)
        self.base_oid = commit
        self._fetched.update(files)
