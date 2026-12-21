"""Installation data key (DEK), wrapped by an OS key protector, with HKDF-derived subkeys."""

from __future__ import annotations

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


class KeyProtector(Protocol):
    def protect(self, data: bytes) -> bytes: ...
    def unprotect(self, blob: bytes) -> bytes: ...


class KeyUnavailableError(Exception):
    """The key file exists but cannot be unwrapped. It is never overwritten automatically."""


def _derive(dek: bytes, label: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=label).derive(dek)


class KeyRing:
    def __init__(self, dek: bytes) -> None:
        if len(dek) != 32:
            raise ValueError("DEK must be 256 bits")
        self.field_key = _derive(dek, b"eva:v1:field")
        self.audit_key = _derive(dek, b"eva:v1:audit")

    def audit_mac(self, data: bytes) -> bytes:
        return hmac.new(self.audit_key, data, hashlib.sha256).digest()

    @classmethod
    def load_or_create(cls, key_dir: Path, protector: KeyProtector) -> KeyRing:
        path = key_dir / KEY_FILE
        if path.exists():
            blob = path.read_bytes()
            if not blob.startswith(MAGIC):
                raise KeyUnavailableError("key file has an unknown format")
            try:
                dek = protector.unprotect(blob[len(MAGIC) :])
            except Exception as exc:
                raise KeyUnavailableError("key file cannot be unwrapped") from exc
            if len(dek) != 32:
                raise KeyUnavailableError("key file holds a key of the wrong size")
            return cls(dek)
        key_dir.mkdir(parents=True, exist_ok=True)
        dek = secrets.token_bytes(32)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(MAGIC + protector.protect(dek))
        os.replace(tmp, path)
        return cls(dek)
