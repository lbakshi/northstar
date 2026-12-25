"""Read a compatible saved SO-101 scene for the trusted local viewer.

This module never starts a task, publishes a map, or accesses a controller.
Its response contains historical geometry only and cannot certify clearance.
"""

from pathlib import Path

from .environment_agent import CONFIG, Replica, library_at, locked
from . import surface_preview
from .scene_store import SceneStore, _rows_valid


def _result(status, *, scene=None, sync="local"):
    return {"status": status, "scene": scene, "sync": sync}


def _scene(library, rows, surface):
    capture = max((p[6] for p in rows), default=0)
    result = dict(device_id=library.identity["device_id"], frame="nominal_arm_base_mm",
                  points=rows, patches=[], objects=[])
    if surface:
        capture = max(capture, max(v[6] for v in surface["vertices"]))
        result["surface"] = surface
    result["capture_ms"] = capture
    return result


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

            surface = None
            if versions:
                candidates = [(version, rows) for version, rows in library.heads().values() if rows]
                if library.conflicts() or len(candidates) > 1:
                    return _result("ambiguous", sync=sync)
                version, rows = candidates[0] if candidates else (None, [])
                if version:
                    surface = library.surface(version)
            else:
                rows = SceneStore(root, workspace=library.identity["workspace"],
                                  device_id=library.identity["device_id"],
                                  calibration=library.identity["calibration"]).load()
            if not _rows_valid(rows):
                return _result("unavailable", sync=sync)
            if not rows:
                return _result("empty", sync=sync)
            return _result("saved", sync=sync, scene=_scene(library, rows, surface))
    except BlockingIOError:
        # During a goal the replica lock stays with Astra. Only read the
        # scoped preview, never a partially imported archive or a new remote.
        try:
            library = library_at(root)
            preview = surface_preview.read(library)
            if preview:
                return dict(_result("saved", scene=_scene(library, [], preview)), preview=True)
        except (OSError, ValueError):
            pass
        return _result("unavailable", sync="busy")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        return _result("unavailable")
