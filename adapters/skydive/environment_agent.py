"""Private spatial replica for one Mac. No connection to the arm or task intake."""

from contextlib import contextmanager
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import plistlib
import secrets
import subprocess
import sys

from . import environment_sync as transport
from .environment_library import EnvironmentLibrary


LABEL = "com.northstar.astra.environments"
CONFIG = "private-environments.json"
WAKE = "environment-outbox"
ROOT = Path(__file__).resolve().parents[2]
# MuJoCo checks for Rosetta with sysctl when loading the wrist calibration.
# Login jobs do not inherit the user's shell PATH.
AGENT_PATH = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"


def _write(path, data):
    temporary = path.with_name("." + secrets.token_hex(12))
    with temporary.open("xb") as stream:
        try:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, path)
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            temporary.unlink(missing_ok=True)


@contextmanager
def locked(root, *, wait):
    # Separate from session.lock, which the queue keeps even while idle.
    with (root / "replica.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        yield


def library_at(root):
    from .task_scene import bench_store
    return EnvironmentLibrary(root, bench_store(root).identity)


def _versions(library):
    # The immutable archives themselves are the durable outbox. A crash
    # between saving a version and waking launchd cannot lose an update.
    return {p.name[len(library.prefix):-2] for p in library.root.glob(library.prefix + "*.z")}


def _digest(versions):
    return sha256("\n".join(sorted(versions)).encode()).hexdigest()


class Replica:
    def __init__(self, library, checkout, origin):
        self.library = library
        self.checkout = Path(checkout)
        self.origin = origin
        self.root = library.root
        scope = sha256((library.scope + origin).encode()).hexdigest()[:32]
        self.ack = self.root / ("environment-receipt-" + scope)

    @classmethod
    def configured(cls, root):
        config = root / CONFIG
        if not config.exists():
            return None
        if config.is_symlink() or config.stat().st_mode & 0o077:
            raise ValueError("Private replica configuration must be owner-only")
        data = json.loads(config.read_text())
        library = library_at(root)
        if data["scope"] != library.scope:
            return None
        if "mode" in data:
            from .encrypted_maps import EncryptedReplica, MODE
            if data["mode"] != MODE or not isinstance(data.get("key_id"), str):
                raise ValueError("Unknown map sharing configuration")
            return EncryptedReplica(library, data["key_id"])
        return cls(library, data["checkout"], data["origin"])

    def pending(self):
        return not self.ack.exists() or self.ack.read_text() != _digest(_versions(self.library))

    def _receipt(self, versions):
        digest = _digest(versions)
        if not self.ack.exists() or self.ack.read_text() != digest:
            _write(self.ack, digest.encode())

    def pull(self):
        transport.sync(self.library, self.checkout, expected_origin=self.origin, fetch_only=True)
        self._receipt(transport.remote_versions(self.checkout, self.library))

    def notify(self):
        if self.pending():
            _write(self.root / WAKE, b"pending\n")

    def publish(self):
        if not self.pending():
            return "current"
        transport.sync(self.library, self.checkout, expected_origin=self.origin)
        # A receipt only follows a successful push or verified no-op. New
        # local writes are serialized with this exchange by replica.lock.
        self._receipt(self.library.export())
        return "conflict" if self.library.conflicts() else "current"


@contextmanager
def around_task(root):
    """Fetch before the first observation. Never perform Git work in motion."""
    if root is None:
        yield
        return
    from .surface_preview import session
    with locked(root, wait=True):
        replica = None
        try:
            replica = Replica.configured(root)
            if replica is not None:
                replica.pull()
        except (ValueError, OSError, KeyError, TypeError, RuntimeError):
            print("Private map sync unavailable. Using local observations.", file=sys.stderr)
        try:
            with session(root):
                yield
        finally:
            if replica:
                try:
                    replica.notify()
                except OSError:
                    print("Map update saved locally. Idle sync will recheck.", file=sys.stderr)


def idle(root):
    """Run once at login, on changes, or on the launchd retry timer."""
    try:
        with locked(root, wait=False):
            replica = Replica.configured(root)
            return replica.publish() if replica else "inactive"
    except BlockingIOError:
        return "busy"
    except (ValueError, OSError, KeyError, TypeError, RuntimeError):
        return "pending"


def configure(root, checkout):
    checkout = checkout.resolve(strict=True)
    if checkout == ROOT or ROOT in checkout.parents or checkout in ROOT.parents:
        raise ValueError("Use a separate private checkout outside Northstar")
    origin, _ = transport._privacy(checkout)
    replica = Replica(library_at(root), checkout, origin)
    replica.pull()
    _write(root / CONFIG, json.dumps(dict(scope=replica.library.scope, origin=origin,
                                        checkout=str(checkout))).encode())
    replica.notify()
    return replica


def configure_encrypted(root):
    from .encrypted_maps import EncryptedReplica, MODE
    replica = EncryptedReplica(library_at(root))
    replica.pull()
    _write(root / CONFIG, json.dumps(dict(scope=replica.library.scope, mode=MODE,
                                        key_id=replica.key_id)).encode())
    replica.notify()
    return replica


def agent_description(root):
    return dict(Label=LABEL, RunAtLoad=True, StartInterval=60, ProcessType="Background",
                WorkingDirectory=str(ROOT), WatchPaths=[str(root / WAKE)],
                EnvironmentVariables=dict(PATH=AGENT_PATH,
                                          NORTHSTAR_WORKSPACE=library_at(root).identity["workspace"]),
                ProgramArguments=[sys.executable, "-B", "-m", "adapters.skydive.environment_agent"])


def install(root, checkout=None, *, encrypted=False):
    """Opt in on this Mac only, for one explicitly selected sharing mode."""
    if encrypted != (checkout is None):
        raise ValueError("Choose one map destination")
    if sys.platform != "darwin":
        raise RuntimeError("Automatic login sync requires macOS")
    agent = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
    if agent.exists() or (root / CONFIG).exists():
        raise RuntimeError("Disable existing private sync before changing its destination")
    agent.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with locked(root, wait=True):
        if encrypted:
            configure_encrypted(root)
        else:
            configure(root, checkout)
        try:
            _write(agent, plistlib.dumps(agent_description(root)))
            subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(agent)], check=True)
        except BaseException:
            (root / CONFIG).unlink(missing_ok=True)
            agent.unlink(missing_ok=True)
            raise


def disable(root):
    agent = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
    with locked(root, wait=True):
        (root / CONFIG).unlink(missing_ok=True)
        if agent.exists():
            subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(agent)], check=True)
            agent.unlink()


if __name__ == "__main__":
    from .astra import STATE
    if (STATE / CONFIG).is_file():
        idle(STATE)
