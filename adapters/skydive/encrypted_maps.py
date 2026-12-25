"""Opt-in encrypted environment versions. Never give the Git adapter plaintext."""

from base64 import urlsafe_b64encode
from hashlib import sha256
import hmac
import os
import secrets
import stat

from .environment_agent import Replica


KEY_FILE = "astra-maps.key"
MARKER = "library.fernet"
MODE = "northstar-fernet-v1"


def create_key(root):
    """Generate once on one Mac. Never print the key or pass it via argv."""
    if root.is_symlink():
        raise ValueError("Expected the private Astra directory")
    path = root / KEY_FILE
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(secrets.token_bytes(64))
        stream.flush()
        os.fsync(stream.fileno())
    return path


def _key(root):
    if root.is_symlink():
        raise ValueError("Expected the private Astra directory")
    fd = os.open(root / KEY_FILE, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_size != 64):
            raise ValueError("Expected an owner-only Astra map key")
        key = os.read(fd, 65)
        if len(key) != 64:
            raise ValueError("Incomplete Astra map key")
        return key
    finally:
        os.close(fd)


class EncryptedReplica(Replica):
    """Share immutable encrypted versions under opaque, repeatable names."""

    def __init__(self, library, key_id=None):
        try:
            from cryptography.fernet import Fernet, InvalidToken
        except ImportError:
            raise RuntimeError("Install the map encryption dependency first") from None
        key = _key(library.root)
        self.key_id = sha256(key).hexdigest()
        if key_id is not None and key_id != self.key_id:
            raise ValueError("The configured map key has changed")
        super().__init__(library, library.root, MODE + self.key_id)
        # Independent random keys for authenticated encryption and for
        # matching names across Macs without exposing the plaintext digests.
        self.cipher = Fernet(urlsafe_b64encode(key[:32]))
        self.invalid = InvalidToken
        self.naming = key[32:]
        self.prefix = self._name("scope:" + library.scope) + "/"
        self.marker = (MODE + ":" + self._name("library")).encode()

    def _name(self, value):
        return hmac.digest(self.naming, value.encode("ascii"), "sha256").hex()

    def _path(self, version):
        return self.prefix + self._name("version:" + version) + ".fernet"

    def _open(self, token):
        try:
            return self.cipher.decrypt(token)
        except self.invalid:
            raise ValueError("Cannot authenticate encrypted map history") from None

    def _exchange(self, *, publish):
        from .map_git import MapGit
        git = MapGit(self.root)
        files = git.fetch()
        if files and (MARKER not in files or self._open(files[MARKER]) != self.marker):
            raise ValueError("Unrecognized map library")
        incoming = {}
        for name, token in files.items():
            if not name.startswith(self.prefix):
                continue
            payload = self._open(token)
            version, data = payload[:32].hex(), payload[32:]
            if name != self._path(version):
                raise ValueError("Encrypted map name mismatch")
            self.library.validate(version, data)
            incoming[version] = data

        # Validate the complete scope before making any version visible.
        for version, data in incoming.items():
            self.library.ingest(version, data)
        if not publish:
            return set(incoming)
        local = self.library.export()
        additions = {}
        for version, data in local.items():
            if version not in incoming:
                self.library.validate(version, data)
                additions[self._path(version)] = self.cipher.encrypt(bytes.fromhex(version) + data)
        if additions:
            if not files:
                additions[MARKER] = self.cipher.encrypt(self.marker)
            git.add(additions)
        return set(local)

    def pull(self):
        self._receipt(self._exchange(publish=False))

    def publish(self):
        if self.pending():
            self._receipt(self._exchange(publish=True))
        return "conflict" if self.library.conflicts() else "current"
