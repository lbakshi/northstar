"""Private, historical SO-101 scene points; never a motion clearance source."""

import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import stat


_MAX_BYTES = 1_000_000
_FRAME = "nominal_arm_base_mm"


def _rows_valid(rows):
    if type(rows) is not list or len(rows) > 4096:
        return False
    for row in rows:
        if type(row) is not list or len(row) != 7:
            return False
        if any(type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 3000
               for v in row[:3]):
            return False
        if any(type(v) is not int or not 0 <= v <= 255
               for v in row[3:6]):
            return False
        if (type(row[6]) is not int
                or not 1_000_000_000_000 <= row[6] <= 10_000_000_000_000):
            return False
    return True


class SceneStore:
    """One identity-scoped file under an existing private directory.

    Caller owns exclusive session locking, calibration fingerprinting, and
    revalidation. Loaded points are always unverified historical observations.
    """

    def __init__(self, root: Path, *, workspace: str, device_id: str, calibration: str):
        if any(type(v) is not str or not v or len(v) > 128
               for v in (workspace, device_id, calibration)):
            raise ValueError("Expected bounded scene identity")
        self.root = Path(root)
        self.identity = {"workspace": workspace, "device_id": device_id,
                         "calibration": calibration, "frame": _FRAME}
        digest = hashlib.sha256(json.dumps(self.identity, sort_keys=True).encode()).hexdigest()[:32]
        self.name = f"scene-{digest}.json"

    def _directory(self):
        if self.root.is_symlink():
            raise ValueError("Scene root must not be a symlink")
        return os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)

    def load(self):
        try:
            directory = self._directory()
            try:
                fd = os.open(self.name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory)
                try:
                    info = os.fstat(fd)
                    if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_BYTES:
                        return []
                    raw = os.read(fd, _MAX_BYTES + 1)
                finally:
                    os.close(fd)
            finally:
                os.close(directory)
            if len(raw) > _MAX_BYTES:
                return []
            value = json.loads(raw)
            if (type(value) is not dict or set(value) != {"identity", "status", "rows"}
                    or value["identity"] != self.identity
                    or value["status"] != "historical_unverified"
                    or not _rows_valid(value["rows"])):
                return []
            return value["rows"]
        except (OSError, ValueError, TypeError, RecursionError, OverflowError):
            return []

    def save(self, rows):
        if not _rows_valid(rows):
            raise ValueError("Expected bounded scene rows")
        payload = json.dumps({"identity": self.identity, "status": "historical_unverified",
                              "rows": rows}, allow_nan=False, separators=(",", ":")).encode()
        if len(payload) > _MAX_BYTES:
            raise ValueError("Scene too large")
        directory = self._directory()
        temporary = f".scene-{secrets.token_hex(12)}.tmp"
        created = False
        try:
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=directory)
            created = True
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.name, src_dir_fd=directory, dst_dir_fd=directory)
            created = False
            os.fsync(directory)
        finally:
            if created:
                os.unlink(temporary, dir_fd=directory)
            os.close(directory)

    def clear(self):
        """Durably replace this identity's scene with an empty tombstone."""
        self.save([])
