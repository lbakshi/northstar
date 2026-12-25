"""Private, historical SO-101 scene points; never a motion clearance source."""

import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import stat


_MAX_BYTES = 1_000_000
_FRAME = "nominal_arm_base_mm"
_TIP_MAX_BYTES = 4096
_TIP_FIELDS = {"xyz_mm", "capture_ms", "views", "sensitivity_mm",
               "max_error_px", "signature", "map_ms", "anchors"}
_SIGNATURE = re.compile(r"[0-9a-f]{64}\Z")
_ANCHOR = re.compile(r"[0-9a-f]{32}\Z")


def _tip_valid(tip):
    if type(tip) is not dict or set(tip) not in (_TIP_FIELDS, _TIP_FIELDS | {"features"}):
        return False
    xyz = tip["xyz_mm"]
    anchors = tip["anchors"]
    return (type(xyz) is list and len(xyz) == 3
            and all(type(v) in (int, float) and math.isfinite(v) and abs(v) <= 3000 for v in xyz)
            and type(tip["capture_ms"]) is int
            and 1_000_000_000_000 <= tip["capture_ms"] <= 10_000_000_000_000
            and type(tip["map_ms"]) is int
            and 1_000_000_000_000 <= tip["map_ms"] <= tip["capture_ms"]
            and type(tip["views"]) is int and 3 <= tip["views"] <= 8
            and type(tip["sensitivity_mm"]) is int and 1 <= tip["sensitivity_mm"] <= 2000
            and type(tip["max_error_px"]) in (int, float)
            and math.isfinite(tip["max_error_px"]) and 0 <= tip["max_error_px"] <= 2.5
            and type(tip["signature"]) is str and bool(_SIGNATURE.fullmatch(tip["signature"]))
            and type(anchors) is list and 8 <= len(anchors) <= 32
            and all(type(v) is str and bool(_ANCHOR.fullmatch(v)) for v in anchors)
            and len(set(anchors)) == len(anchors)
            and ("features" not in tip or
                 (type(tip["features"]) is list and len(tip["features"]) == len(anchors)
                  and all(v is None or (type(v) is str and _SIGNATURE.fullmatch(v))
                          for v in tip["features"]))))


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
    """Identity-scoped points and optional tip under an existing private directory.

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
        self.tip_name = f"tip-{digest}.json"

    def _directory(self):
        if self.root.is_symlink():
            raise ValueError("Scene root must not be a symlink")
        return os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)

    def _read(self, name, key, limit, validate):
        try:
            directory = self._directory()
            try:
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
                try:
                    info = os.fstat(fd)
                    if (not stat.S_ISREG(info.st_mode) or info.st_size > limit
                            or (key == "tip" and stat.S_IMODE(info.st_mode) & 0o077)):
                        return None
                    raw = os.read(fd, limit + 1)
                finally:
                    os.close(fd)
            finally:
                os.close(directory)
            if len(raw) > limit:
                return None
            value = json.loads(raw)
            if (type(value) is not dict or set(value) != {"identity", "status", key}
                    or value["identity"] != self.identity
                    or value["status"] != "historical_unverified"
                    or not validate(value[key])):
                return None
            return value[key]
        except (OSError, ValueError, TypeError, RecursionError, OverflowError):
            return None

    def _write(self, name, key, value, limit):
        payload = json.dumps({"identity": self.identity, "status": "historical_unverified",
                              key: value}, allow_nan=False, separators=(",", ":")).encode()
        if len(payload) > limit:
            raise ValueError("Scene record too large")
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
            os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
            created = False
            os.fsync(directory)
        finally:
            if created:
                os.unlink(temporary, dir_fd=directory)
            os.close(directory)

    def load(self):
        return self._read(self.name, "rows", _MAX_BYTES, _rows_valid) or []

    def save(self, rows):
        if not _rows_valid(rows):
            raise ValueError("Expected bounded scene rows")
        self._write(self.name, "rows", rows, _MAX_BYTES)

    def clear(self):
        """Durably replace this identity's scene with an empty tombstone."""
        self.clear_tip()
        self.save([])

    def load_tip(self):
        return self._read(self.tip_name, "tip", _TIP_MAX_BYTES, _tip_valid)

    def save_tip(self, tip):
        if not _tip_valid(tip):
            raise ValueError("Expected bounded, validated tip evidence")
        self._write(self.tip_name, "tip", tip, _TIP_MAX_BYTES)

    def clear_tip(self):
        directory = self._directory()
        try:
            try:
                os.unlink(self.tip_name, dir_fd=directory)
            except FileNotFoundError:
                pass
            os.fsync(directory)
        finally:
            os.close(directory)
