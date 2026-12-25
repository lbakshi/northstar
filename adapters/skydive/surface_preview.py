"""Short-lived, display-only updates while the runner owns the replica lock."""

from contextlib import contextmanager
from contextvars import ContextVar
import fcntl
import json
import os
from pathlib import Path
import stat
from tempfile import NamedTemporaryFile

from .environment_library import _surface_valid


_ACTIVE = ContextVar("surface_preview", default=None)
_LIMIT = 1_000_000


@contextmanager
def session(root):
    """Publish only from this task. Process exit releases any preview lock."""
    state = {"root": Path(root), "file": None}
    token = _ACTIVE.set(state)
    try:
        yield
    finally:
        _ACTIVE.reset(token)
        if state["file"]:
            state["file"].close()
            try:
                state["path"].unlink(missing_ok=True)
            except OSError:
                pass  # Readers reject any unlocked file, even after a crash.


def show(library, surface):
    state = _ACTIVE.get()
    if not state or library.root != state["root"]:
        return
    if not surface:
        if state["file"]:
            state["file"].close()
        return
    path = library.root / ("preview-" + library.scope + ".json")
    payload = json.dumps(surface, separators=(",", ":"), allow_nan=False).encode()
    if len(payload) > _LIMIT:
        return
    # Atomic replacement and a lock on the new inode allow the private
    # companion to read without ever waiting on a running goal.
    stream = NamedTemporaryFile(dir=library.root, delete=False)
    try:
        fcntl.flock(stream, fcntl.LOCK_EX)
        stream.write(payload)
        stream.flush()
        os.replace(stream.name, path)
    except BaseException:
        stream.close()
        Path(stream.name).unlink(missing_ok=True)
        raise
    if state["file"]:
        state["file"].close()
    state.update(file=stream, path=path)


def read(library):
    """Only a live writer may supply a preview. It cannot enter map sync."""
    path = library.root / ("preview-" + library.scope + ".json")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_mode & 0o077 or info.st_size > _LIMIT):
                return None
            try:
                fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
                return None
            except BlockingIOError:
                surface = json.loads(stream.read(_LIMIT + 1))
                return surface if _surface_valid(surface) else None
    except (OSError, ValueError, RecursionError):
        return None
