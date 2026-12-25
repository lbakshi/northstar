"""Private immutable history of unverified points and display surfaces."""

import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import zlib

from .scene_store import _rows_valid


_ID = re.compile(r"[0-9a-f]{16,64}\Z")
_MAX = 1_000_000


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _surface_valid(surface):
    """Bound and check display-only triangles in the nominal arm base frame."""
    if type(surface) is not dict or set(surface) != {"vertices", "triangles"}:
        return False
    vertices, triangles = surface["vertices"], surface["triangles"]
    if (type(vertices) is not list or not 3 <= len(vertices) <= 8192
            or type(triangles) is not list or not 1 <= len(triangles) <= 14500):
        return False
    for vertex in vertices:
        if (type(vertex) is not list or len(vertex) != 7
                or any(type(value) is not int or abs(value) > 3000 for value in vertex[:3])
                or any(type(value) is not int or not 0 <= value <= 255
                       for value in vertex[3:6])
                or type(vertex[6]) is not int
                or not 1_000_000_000_000 <= vertex[6] <= 10_000_000_000_000):
            return False
    seen = set()
    for face in triangles:
        if (type(face) is not list or len(face) != 3
                or any(type(index) is not int or not 0 <= index < len(vertices)
                       for index in face)
                or len(set(face)) != 3):
            return False
        key = tuple(sorted(face))
        if key in seen:
            return False
        seen.add(key)
        a, b, c = (vertices[index] for index in face)
        if a[6] != b[6] or a[6] != c[6]:
            return False
        ab = [b[axis] - a[axis] for axis in range(3)]
        ac = [c[axis] - a[axis] for axis in range(3)]
        cross = (ab[1] * ac[2] - ab[2] * ac[1],
                 ab[2] * ac[0] - ab[0] * ac[2],
                 ab[0] * ac[1] - ab[1] * ac[0])
        if not any(cross):
            return False
    return True


class EnvironmentLibrary:
    """Caller supplies an existing private root and serializes writes."""

    def __init__(self, root: Path, identity: dict):
        if (type(identity) is not dict
                or set(identity) != {"workspace", "device_id", "calibration", "frame"}
                or identity["frame"] != "nominal_arm_base_mm"
                or any(type(identity[key]) is not str or not identity[key] or len(identity[key]) > 128
                       for key in ("workspace", "device_id", "calibration"))):
            raise ValueError("Invalid environment identity")
        self.root = Path(root)
        self.identity = dict(identity)
        self.scope = hashlib.sha256(_json(identity)).hexdigest()
        self.prefix = "environment-" + self.scope[:32] + "-"

    def _directory(self):
        if self.root.is_symlink():
            raise ValueError("Environment root must not be a symlink")
        return os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)

    def _name(self, version):
        return self.prefix + version + ".z"

    def _decode(self, version, compressed):
        if (type(version) is not str or not _ID.fullmatch(version)
                or type(compressed) is not bytes or len(compressed) > _MAX):
            raise ValueError("Invalid environment version")
        try:
            inflater = zlib.decompressobj()
            raw = inflater.decompress(compressed, _MAX + 1)
            if (len(raw) > _MAX or not inflater.eof or inflater.unused_data
                    or inflater.unconsumed_tail):
                raise ValueError("Invalid compressed environment")
            value = json.loads(raw)
        except (zlib.error, UnicodeError, RecursionError, OverflowError) as exc:
            raise ValueError("Invalid environment payload") from exc
        basic = {"scope", "schema", "frame", "env_id", "parents", "rows", "status", "clear"}
        if (hashlib.sha256(raw).hexdigest() != version or type(value) is not dict
                or _json(value) != raw
                or (value.get("schema") == "environment-v1" and set(value) != basic)
                or (value.get("schema") == "environment-v2" and set(value) != basic | {"surface"})
                or value.get("schema") not in ("environment-v1", "environment-v2")
                or value["scope"] != self.scope
                or value["frame"] != "nominal_arm_base_mm"
                or type(value["env_id"]) is not str or not _ID.fullmatch(value["env_id"])
                or type(value["parents"]) is not list or len(value["parents"]) > 1024
                or len(set(value["parents"])) != len(value["parents"])
                or any(type(p) is not str or not _ID.fullmatch(p) for p in value["parents"])
                or not _rows_valid(value["rows"])
                or value["status"] != "historical_unverified"
                or type(value["clear"]) is not bool
                or (value["clear"] and value["rows"])
                or (value["schema"] == "environment-v2"
                    and (not value["rows"] or value["clear"]
                         or not _surface_valid(value["surface"])))):
            raise ValueError("Invalid environment content")
        return value

    def _all(self):
        versions = {}
        directory = self._directory()
        try:
            for name in os.listdir(directory):
                if not name.startswith(self.prefix) or not name.endswith(".z"):
                    continue
                version = name[len(self.prefix):-2]
                if not _ID.fullmatch(version):
                    continue
                try:
                    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory)
                    try:
                        info = os.fstat(fd)
                        if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX:
                            continue
                        data = os.read(fd, _MAX + 1)
                    finally:
                        os.close(fd)
                    versions[version] = (self._decode(version, data), data)
                except (OSError, ValueError, TypeError):
                    continue
        finally:
            os.close(directory)
        return versions

    @staticmethod
    def _tips(versions, env_id):
        related = {v: data[0] for v, data in versions.items() if data[0]["env_id"] == env_id}
        children = {p for item in related.values() for p in item["parents"] if p in related}
        tips = {v for v in related if v not in children}
        # A clear is a durable frontier: late imports of earlier divergent
        # versions cannot silently restore observations that were cleared.
        clears = {v for v, item in related.items() if item["clear"]}
        if clears:
            def after_clear(version):
                stack, seen = [version], set()
                while stack:
                    current = stack.pop()
                    if current in clears:
                        return True
                    if current not in seen and current in related:
                        seen.add(current)
                        stack.extend(related[current]["parents"])
                return False
            tips = {v for v in tips if after_clear(v)}
        return tips

    def heads(self):
        versions = self._all()
        result = {}
        for env_id in {data[0]["env_id"] for data in versions.values()}:
            tips = self._tips(versions, env_id)
            if len(tips) == 1:
                version = next(iter(tips))
                result[env_id] = (version, versions[version][0]["rows"])
        return result

    def conflicts(self):
        versions = self._all()
        return {env_id for env_id in {data[0]["env_id"] for data in versions.values()}
                if len(self._tips(versions, env_id)) > 1}

    def _put(self, value):
        raw = _json(value)
        if len(raw) > _MAX:
            raise ValueError("Environment too large")
        version = hashlib.sha256(raw).hexdigest()
        compressed = zlib.compress(raw, 9)
        self.ingest(version, compressed)
        return version

    def save(self, env_id, rows, *, parent=None, surface=None):
        if (type(env_id) is not str or not _ID.fullmatch(env_id) or not _rows_valid(rows)
                or (surface is not None and (not rows or not _surface_valid(surface)))):
            raise ValueError("Invalid environment rows or id")
        versions = self._all()
        if parent is not None and (type(parent) is not str or parent not in versions
                                   or versions[parent][0]["env_id"] != env_id):
            raise ValueError("Unknown environment parent")
        value = {"scope": self.scope,
                 "schema": "environment-v2" if surface is not None else "environment-v1",
                 "frame": "nominal_arm_base_mm", "env_id": env_id,
                 "parents": [] if parent is None else [parent], "rows": rows,
                 "status": "historical_unverified", "clear": False}
        if surface is not None:
            value["surface"] = surface
        return self._put(value)

    def surface(self, version):
        """Return a validated archived display surface, or None for legacy and clears."""
        if type(version) is not str or not _ID.fullmatch(version):
            raise ValueError("Invalid environment version")
        entry = self._all().get(version)
        if entry is None:
            raise ValueError("Unknown environment version")
        return entry[0].get("surface")

    def clear(self):
        versions = self._all()
        for env_id in {data[0]["env_id"] for data in versions.values()}:
            parents = sorted(self._tips(versions, env_id))
            if not parents:
                continue
            self._put({"scope": self.scope, "schema": "environment-v1",
                       "frame": "nominal_arm_base_mm", "env_id": env_id, "parents": parents,
                       "rows": [], "status": "historical_unverified", "clear": True})

    def export(self):
        return {version: data for version, (_, data) in self._all().items()}

    def validate(self, version_id, compressed_bytes):
        """Check scope, digest, schema and point limits without a disk write."""
        self._decode(version_id, compressed_bytes)

    def ingest(self, version_id, compressed_bytes):
        self._decode(version_id, compressed_bytes)
        directory = self._directory()
        name = self._name(version_id)
        temp = ".environment-" + secrets.token_hex(12) + ".tmp"
        created = False
        try:
            try:
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory)
            except FileNotFoundError:
                pass
            else:
                try:
                    info = os.fstat(fd)
                    if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX:
                        raise ValueError("Invalid stored environment")
                    self._decode(version_id, os.read(fd, _MAX + 1))
                finally:
                    os.close(fd)
                return
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=directory)
            created = True
            with os.fdopen(fd, "wb") as stream:
                stream.write(compressed_bytes)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(temp, name, src_dir_fd=directory, dst_dir_fd=directory,
                    follow_symlinks=False)
            os.fsync(directory)
        finally:
            if created:
                os.unlink(temp, dir_fd=directory)
            os.close(directory)
