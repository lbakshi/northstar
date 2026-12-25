"""Read a compatible saved SO-101 scene for the trusted local viewer.

This module never starts a task, publishes a map, or accesses a controller.
Its response contains historical geometry only and cannot certify clearance.
"""

from pathlib import Path

from .environment_agent import CONFIG, Replica, library_at, locked
from .scene_store import SceneStore, _rows_valid


def _result(status, *, scene=None, sync="local"):
    return {"status": status, "scene": scene, "sync": sync}


def snapshot(root, *, refresh=False):
    """Return one scoped saved scene, optionally fetching configured versions.

    A clear tip, conflicting versions, an invalid archive, or multiple possible
    environments never falls back to an older cache. Refresh may update only
    private local archives and its receipt through the existing replica.
    """
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        return _result("unavailable")
    try:
        with locked(root, wait=False):
            sync = "local"
            if refresh:
                try:
                    replica = Replica.configured(root)
                    if replica is not None:
                        replica.pull()
                        sync = "current"
                    elif (root / CONFIG).exists():
                        sync = "offline"
                except (OSError, ValueError, KeyError, TypeError, RuntimeError):
                    # A failed fetch cannot discard compatible local history.
                    sync = "offline"

            library = library_at(root)
            versions = library.export()
            expected = {library.prefix + version + ".z" for version in versions}
            available = {entry.name for entry in root.glob(library.prefix + "*.z")}
            if expected != available:
                return _result("unavailable", sync=sync)

            if versions:
                candidates = [rows for _, rows in library.heads().values() if rows]
                if library.conflicts() or len(candidates) > 1:
                    return _result("ambiguous", sync=sync)
                rows = candidates[0] if candidates else []
            else:
                rows = SceneStore(root, workspace=library.identity["workspace"],
                                  device_id=library.identity["device_id"],
                                  calibration=library.identity["calibration"]).load()
            if not _rows_valid(rows):
                return _result("unavailable", sync=sync)
            if not rows:
                return _result("empty", sync=sync)
            return _result("saved", sync=sync, scene={
                "device_id": library.identity["device_id"],
                "frame": "nominal_arm_base_mm",
                "capture_ms": max(point[6] for point in rows),
                "points": [point.copy() for point in rows],
                # Archived points lack the paired camera pose needed to
                # establish a supported face or appearance group.
                "patches": [], "objects": [],
            })
    except BlockingIOError:
        return _result("unavailable", sync="busy")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        return _result("unavailable")
