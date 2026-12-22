"""Installation data key (DEK), wrapped by an OS key protector, with HKDF-derived subkeys."""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import os
import secrets
from pathlib import Path
from typing import Protocol

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

MAGIC = b"EVAK1"
KEY_FILE = "dek.v1.bin"
NEXT_KEY_FILE = "dek.next.bin"  # exists only while the data key is being changed


class KeyProtector(Protocol):
    def protect(self, data: bytes) -> bytes: ...
    def unprotect(self, blob: bytes) -> bytes: ...


class KeyUnavailableError(Exception):
    """The key file exists but cannot be unwrapped. It is never overwritten automatically."""


class KeyMissingError(KeyUnavailableError):
    """Eva's data exists but its key file is gone. No replacement key is made."""


class KeyMismatchError(KeyUnavailableError):
    """The key opens but does not belong to this database. Nothing is changed."""


def _derive(dek: bytes, label: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=label).derive(dek)


class KeyRing:
    def __init__(self, dek: bytes) -> None:
        if len(dek) != 32:
            raise ValueError("DEK must be 256 bits")
        self.adopt(dek)

    def adopt(self, dek: bytes) -> None:
        """Use another data key from now on. Every seal is computed with the current one."""
        self.dek = dek
        self.field_key = _derive(dek, b"eva:v1:field")
        self.audit_key = _derive(dek, b"eva:v1:audit")
        self._check_key = _derive(dek, b"eva:v1:key-check")

    def key_check(self) -> str:
        """A value that identifies this key without revealing it, stored beside the data."""
        return hmac.new(self._check_key, b"eva:v1:key-check", hashlib.sha256).hexdigest()

    def audit_mac(self, data: bytes) -> bytes:
        return hmac.new(self.audit_key, data, hashlib.sha256).digest()

    @classmethod
    def load_or_create(
        cls, key_dir: Path, protector: KeyProtector, *, require_existing: bool = False
    ) -> KeyRing:
        """Load the key, or create one for a new installation. With require_existing (Eva's
        database already exists) a missing key is an error: a new key could not read the data."""
        path = key_dir / KEY_FILE
        if path.exists():
            return cls(read_key(path, protector))
        if require_existing:
            raise KeyMissingError("the key file is missing")
        key_dir.mkdir(parents=True, exist_ok=True)
        dek = secrets.token_bytes(32)
        write_durably(path, MAGIC + protector.protect(dek))
        return cls(dek)


def read_key(path: Path, protector: KeyProtector) -> bytes:
    blob = path.read_bytes()
    if not blob.startswith(MAGIC):
        raise KeyUnavailableError("key file has an unknown format")
    try:
        dek = protector.unprotect(blob[len(MAGIC) :])
    except Exception as exc:
        raise KeyUnavailableError("key file cannot be unwrapped") from exc
    if len(dek) != 32:
        raise KeyUnavailableError("key file holds a key of the wrong size")
    return dek


def write_durably(path: Path, data: bytes) -> None:
    """Whole and on the disk, or not there at all: a power cut must not lose a key."""
    tmp = path.with_suffix(".tmp")
    try:
        with tmp.open("wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)
        raise
