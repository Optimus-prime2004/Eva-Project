"""The recovery code: a second way to open Eva's data key, kept by the owner on paper.

The code is 130 random bits. Argon2id turns it into a key that wraps the data key with AES-256-GCM
in ``keys\\recovery.v1.bin``. The code itself is never stored or logged.

Replacing the code also replaces the data key, so an old code with an old copy of the wrap opens
nothing that exists now. The change is made in this order: write the new key and wrap beside the
old ones, move the database over in one transaction, then rename. The database records which key
it needs, so after an interruption ``settle_key_change`` can always tell which files are right.
"""

from __future__ import annotations

import contextlib
import json
import secrets
import sqlite3
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

from eva.core.audit.events import MacFn
from eva.core.clock import Clock
from eva.core.ports import CodeCheck, Tx
from eva.infra.files import remove_file
from eva.infra.security.keyring import (
    KEY_FILE,
    MAGIC,
    NEXT_KEY_FILE,
    KeyProtector,
    KeyRing,
    KeyUnavailableError,
    read_key,
    write_durably,
)
from eva.infra.storage.store import SqliteStore

RECOVERY_FILE = "recovery.v1.bin"
NEXT_RECOVERY_FILE = "recovery.next.bin"
ATTEMPTS_FILE = "attempts.v1.json"
WRAP_MAGIC = b"EVAR1"
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # Crockford Base32: no I, L, O or U
CODE_LENGTH = 26
GROUPS = (5, 5, 5, 5, 6)
_LOOKALIKES = str.maketrans({"I": "1", "L": "1", "O": "0", "-": "", " ": ""})
# Argon2id cost: about 0.1 s on the owner's PC. Kept in the file, so it can be raised later.
MEMORY_KIB, PASSES, LANES = 64 * 1024, 3, 4
MAX_MEMORY_KIB, MAX_PASSES, MAX_LANES = 1024 * 1024, 16, 16

FREE_TRIES = 5
LONGEST_WAIT = 15 * 60


def make_code() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
    return format_code(raw)


def format_code(raw: str) -> str:
    parts, start = [], 0
    for size in GROUPS:
        parts.append(raw[start : start + size])
        start += size
    return "-".join(parts)


def clean_code(text: str) -> str | None:
    """The code as typed, in any case, with or without its dashes; None if it can't be one."""
    raw = "".join(text.split()).upper().translate(_LOOKALIKES)
    return raw if len(raw) == CODE_LENGTH and all(c in ALPHABET for c in raw) else None


def _wrap_key(raw: str, salt: bytes, memory: int, passes: int, lanes: int) -> bytes:
    kdf = Argon2id(salt=salt, length=32, iterations=passes, lanes=lanes, memory_cost=memory)
    return kdf.derive(raw.encode("ascii"))


def wrap(code: str, ring: KeyRing) -> bytes:
    raw = clean_code(code)
    if raw is None:
        raise ValueError("not a recovery code")
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    header = json.dumps(
        {
            "key": ring.key_check(),
            "salt": salt.hex(),
            "nonce": nonce.hex(),
            "memory_kib": MEMORY_KIB,
            "passes": PASSES,
            "lanes": LANES,
        },
        sort_keys=True,
    ).encode()
    key = _wrap_key(raw, salt, MEMORY_KIB, PASSES, LANES)
    sealed = AESGCM(key).encrypt(nonce, ring.dek, WRAP_MAGIC + header)
    return WRAP_MAGIC + len(header).to_bytes(2, "big") + header + sealed


def _split(blob: bytes) -> tuple[dict[str, object], bytes, bytes] | None:
    if not blob.startswith(WRAP_MAGIC) or len(blob) < len(WRAP_MAGIC) + 2:
        return None
    start = len(WRAP_MAGIC) + 2
    size = int.from_bytes(blob[start - 2 : start], "big")
    header = blob[start : start + size]
    try:
        fields = json.loads(header)
    except ValueError:
        return None
    return (fields, header, blob[start + size :]) if isinstance(fields, dict) else None


def unwrap(code: str, blob: bytes) -> bytes | None:
    """The data key, or None for a wrong code or a damaged file."""
    raw, parts = clean_code(code), _split(blob)
    if raw is None or parts is None:
        return None
    fields, header, sealed = parts
    memory, passes, lanes = (fields.get(k) for k in ("memory_kib", "passes", "lanes"))
    if not (isinstance(memory, int) and isinstance(passes, int) and isinstance(lanes, int)):
        return None
    if not (memory <= MAX_MEMORY_KIB and passes <= MAX_PASSES and lanes <= MAX_LANES):
        return None  # an edited file must not make Eva use all of the PC's memory
    try:
        salt, nonce = bytes.fromhex(str(fields["salt"])), bytes.fromhex(str(fields["nonce"]))
        key = _wrap_key(raw, salt, memory, passes, lanes)
        dek = AESGCM(key).decrypt(nonce, sealed, WRAP_MAGIC + header)
    except InvalidTag, ValueError, KeyError, OverflowError:
        return None
    return dek if len(dek) == 32 else None


def _belongs_to(path: Path) -> str | None:
    """Which data key a wrap holds, by its key check."""
    try:
        parts = _split(path.read_bytes())
    except OSError:
        return None
    return None if parts is None else str(parts[0].get("key"))


def recovery_file(key_dir: Path, key_check: str | None) -> Path | None:
    """The wrap for the key the database needs; also during and after a change cut short."""
    for name in (RECOVERY_FILE, NEXT_RECOVERY_FILE):
        path = key_dir / name
        if path.exists() and key_check is not None and _belongs_to(path) == key_check:
            return path
    return None


def settle_key_change(key_dir: Path, key_check: str | None, protector: KeyProtector) -> None:
    """Finish or undo a key change that was cut short: files made for the key the database needs
    take their place, and others go. Does nothing when no change was under way."""
    if key_check is None:
        return
    next_key, next_wrap = key_dir / NEXT_KEY_FILE, key_dir / NEXT_RECOVERY_FILE
    if next_key.exists():
        try:
            belongs = KeyRing(read_key(next_key, protector)).key_check() == key_check
        except KeyUnavailableError:
            return  # another account or PC: the recovery code decides, and nothing is lost
        if belongs:
            next_key.replace(key_dir / KEY_FILE)
        else:
            remove_file(next_key)
    if next_wrap.exists():
        if _belongs_to(next_wrap) == key_check:
            next_wrap.replace(key_dir / RECOVERY_FILE)
        else:
            remove_file(next_wrap)


class AttemptLimiter:
    """Slows down guessing. The count is on disk before a code is checked, so closing Eva does not
    win a free try. The wait runs on the monotonic clock and starts again in full with each
    start of Eva, so neither a restart nor the PC's clock shortens it."""

    def __init__(self, key_dir: Path, clock: Clock) -> None:
        self._path = key_dir / ATTEMPTS_FILE
        self._clock = clock
        self._failures, self._unreported = self._load()
        self._ready_at = clock.monotonic() + self._wait_for(self._failures)

    @staticmethod
    def _wait_for(failures: int) -> int:
        over = failures - FREE_TRIES
        return 0 if over < 0 else min(LONGEST_WAIT, 2 ** min(over, 20))

    def _load(self) -> tuple[int, int]:
        if not self._path.exists():
            return 0, 0
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            return max(0, int(data["failures"])), max(0, int(data["unreported"]))
        except OSError, ValueError, KeyError, TypeError:
            return FREE_TRIES + 10, 1  # an unreadable count means the longest wait, not none

    def _save(self) -> None:
        data = {"failures": self._failures, "unreported": self._unreported}
        write_durably(self._path, json.dumps(data).encode())

    def wait_seconds(self) -> int:
        left = self._ready_at - self._clock.monotonic()
        return max(0, int(left) + (left > int(left)))

    def count_try(self) -> None:
        self._failures += 1
        self._unreported += 1
        self._save()
        self._ready_at = self._clock.monotonic() + self._wait_for(self._failures)

    def succeeded(self) -> None:
        """That try was right after all."""
        self._failures, self._unreported = 0, max(0, self._unreported - 1)
        self._ready_at = self._clock.monotonic()
        self._save()

    @property
    def unreported(self) -> int:
        return self._unreported

    def mark_reported(self) -> None:
        if self._unreported:
            self._unreported = 0
            self._save()


def try_code(code: str, path: Path | None, limiter: AttemptLimiter) -> tuple[CodeCheck, bytes]:
    """One counted try. Something that can't be a code at all (a letter short) is not counted."""
    wait = limiter.wait_seconds()
    if wait or path is None or clean_code(code) is None:
        return CodeCheck(False, wait), b""
    limiter.count_try()
    dek = unwrap(code, path.read_bytes())
    if dek is None:
        return CodeCheck(False, limiter.wait_seconds()), b""
    limiter.succeeded()
    return CodeCheck(True), dek


def restore_key(key_dir: Path, dek: bytes, protector: KeyProtector, now: datetime) -> None:
    """Put back a data key the recovery code opened. The key file that could not be used is kept
    under another name; nothing is overwritten."""
    path = key_dir / KEY_FILE
    if path.exists():
        path.rename(key_dir / f"dek.v1.old-{now:%Y%m%dT%H%M%S}")
    write_durably(path, MAGIC + protector.protect(dek))


class FileRecoveryVault:
    """The recovery code while Eva is running, for the core."""

    def __init__(
        self,
        store: SqliteStore,
        keyring: KeyRing,
        key_dir: Path,
        protector: KeyProtector,
        limiter: AttemptLimiter,
    ) -> None:
        self._store = store
        self._ring = keyring
        self._dir = key_dir
        self._protector = protector
        self._limiter = limiter

    def exists(self) -> bool:
        return recovery_file(self._dir, self._ring.key_check()) is not None

    def new_code(self) -> str:
        return make_code()

    def same(self, typed: str, code: str) -> bool:
        raw = clean_code(typed)
        return raw is not None and raw == clean_code(code)

    def save(self, code: str) -> None:
        if self.exists():
            raise RuntimeError("a recovery code exists; replacing it changes the data key")
        write_durably(self._dir / RECOVERY_FILE, wrap(code, self._ring))

    def withdraw(self) -> None:
        remove_file(self._dir / RECOVERY_FILE)

    def replace(self, code: str, reseal: Callable[[Tx, MacFn, MacFn], None]) -> None:
        old = KeyRing(self._ring.dek)
        new = KeyRing(secrets.token_bytes(32))
        next_key, next_wrap = self._dir / NEXT_KEY_FILE, self._dir / NEXT_RECOVERY_FILE
        try:
            write_durably(next_key, MAGIC + self._protector.protect(new.dek))
            write_durably(next_wrap, wrap(code, new))
            self._store.rekey(old, new, reseal)  # its commit is the moment of the change
        except BaseException:
            # The database says which key it needs, also when the commit itself reported an
            # error. If it can't be read now, both files stay and the next start decides.
            settle_key_change(self._dir, self._store.key_check(), self._protector)
            if self._store.key_check() != new.key_check():
                raise
        self._store.use_key(new)
        self._ring.adopt(new.dek)
        with contextlib.suppress(OSError):  # a file held open: the next start finishes this
            settle_key_change(self._dir, new.key_check(), self._protector)
        # The new code counts from here. Tidying up must not make it look as if it failed.
        with contextlib.suppress(sqlite3.Error):
            self._store.compact()  # pages written with the old key leave the write-ahead log

    def check(self, code: str) -> CodeCheck:
        path = recovery_file(self._dir, self._ring.key_check())
        result, dek = try_code(code, path, self._limiter)
        return result if not result.ok or dek == self._ring.dek else CodeCheck(False)

    def wait_seconds(self) -> int:
        return self._limiter.wait_seconds()

    def unreported_failures(self) -> int:
        return self._limiter.unreported

    def mark_reported(self) -> None:
        self._limiter.mark_reported()
