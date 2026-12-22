from __future__ import annotations

import sys
from pathlib import Path

import pytest

from eva.infra.security.cipher import DecryptionError, FieldCipher
from eva.infra.security.keyring import KeyRing, KeyUnavailableError
from tests.helpers import FakeProtector

KEY = bytes(range(32))


def test_cipher_round_trip_and_randomised() -> None:
    c = FieldCipher(KEY)
    a = c.encrypt("காலை வணக்கம்".encode(), "eva:v1:t:c:1")
    b = c.encrypt("காலை வணக்கம்".encode(), "eva:v1:t:c:1")
    assert a != b
    assert c.decrypt(a, "eva:v1:t:c:1").decode() == "காலை வணக்கம்"


def test_cipher_tamper_detected() -> None:
    c = FieldCipher(KEY)
    blob = bytearray(c.encrypt(b"secret", "aad"))
    blob[-1] ^= 1
    with pytest.raises(DecryptionError):
        c.decrypt(bytes(blob), "aad")


def test_cipher_aad_binds_row() -> None:
    c = FieldCipher(KEY)
    blob = c.encrypt(b"secret", "eva:v1:reminders:title_enc:ROW1")
    with pytest.raises(DecryptionError):
        c.decrypt(blob, "eva:v1:reminders:title_enc:ROW2")


def test_cipher_rejects_unknown_version() -> None:
    c = FieldCipher(KEY)
    blob = b"\x02" + c.encrypt(b"x", "a")[1:]
    with pytest.raises(DecryptionError):
        c.decrypt(blob, "a")


def test_cipher_requires_256_bit_key() -> None:
    with pytest.raises(ValueError):
        FieldCipher(b"short")


def test_keyring_create_then_load_same_keys(tmp_path: Path) -> None:
    k1 = KeyRing.load_or_create(tmp_path / "keys", FakeProtector())
    k2 = KeyRing.load_or_create(tmp_path / "keys", FakeProtector())
    assert k1.field_key == k2.field_key
    assert k1.audit_mac(b"x") == k2.audit_mac(b"x")
    assert k1.field_key != k1.audit_key


def test_keyring_never_overwrites_unreadable_key(tmp_path: Path) -> None:
    KeyRing.load_or_create(tmp_path / "keys", FakeProtector())
    key_file = next((tmp_path / "keys").iterdir())
    key_file.write_bytes(b"EVAK1garbage")
    with pytest.raises(KeyUnavailableError):
        KeyRing.load_or_create(tmp_path / "keys", FakeProtector())
    assert key_file.read_bytes() == b"EVAK1garbage"


def test_key_file_holds_no_raw_key(tmp_path: Path) -> None:
    k = KeyRing.load_or_create(tmp_path / "keys", FakeProtector())
    raw = next((tmp_path / "keys").iterdir()).read_bytes()
    assert k.field_key not in raw and k.audit_key not in raw


@pytest.mark.windows_only
@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only")
def test_dpapi_round_trip_and_tamper() -> None:
    from eva.infra.security.dpapi import DpapiKeyProtector

    p = DpapiKeyProtector()
    blob = p.protect(b"synthetic secret bytes")
    assert b"synthetic secret bytes" not in blob
    assert p.unprotect(blob) == b"synthetic secret bytes"
    bad = bytearray(blob)
    bad[len(bad) // 2] ^= 0xFF
    with pytest.raises(OSError):
        p.unprotect(bytes(bad))


@pytest.mark.windows_only
@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only")
def test_dpapi_keyring_round_trip(tmp_path: Path) -> None:
    from eva.infra.security.dpapi import DpapiKeyProtector

    k1 = KeyRing.load_or_create(tmp_path / "keys", DpapiKeyProtector())
    k2 = KeyRing.load_or_create(tmp_path / "keys", DpapiKeyProtector())
    assert k1.field_key == k2.field_key


# -- E0.1: key recovery (L10) ---------------------------------------------------------------------


def test_missing_key_with_existing_data_is_refused_not_replaced(tmp_path: Path) -> None:
    from eva.infra.security.keyring import KEY_FILE, KeyMissingError

    with pytest.raises(KeyMissingError):
        KeyRing.load_or_create(tmp_path / "keys", FakeProtector(), require_existing=True)
    assert not (tmp_path / "keys" / KEY_FILE).exists()  # no replacement key was made


def test_store_detects_a_different_key(tmp_path: Path) -> None:
    from eva.infra.security.keyring import KeyMismatchError
    from eva.infra.storage.store import open_store

    first = KeyRing.load_or_create(tmp_path / "keys", FakeProtector())
    store = open_store(tmp_path / "eva.db", first, backup_dir=tmp_path / "backups")
    store.close()
    other = KeyRing.load_or_create(tmp_path / "other-keys", FakeProtector())
    before = (tmp_path / "eva.db").read_bytes()
    with pytest.raises(KeyMismatchError):
        open_store(tmp_path / "eva.db", other, backup_dir=tmp_path / "backups")
    assert (tmp_path / "eva.db").read_bytes() == before  # nothing was changed
    reopened = open_store(tmp_path / "eva.db", first, backup_dir=tmp_path / "backups")
    reopened.close()


def test_first_open_of_an_older_database_proves_the_key_before_trusting_it(
    tmp_path: Path,
) -> None:
    # A database from before E0.1 has no key check value. Recording whichever key opened it
    # first trusted a wrong key (left by E0 when its keys folder was deleted) and then
    # refused the right one.
    import sqlite3

    from eva.core.application import EvaCore
    from eva.core.clock import ManualClock
    from eva.infra.security.keyring import KeyMismatchError
    from eva.infra.storage.store import KEY_CHECK, open_store
    from tests.helpers import T0

    right = KeyRing.load_or_create(tmp_path / "keys", FakeProtector())
    store = open_store(tmp_path / "eva.db", right, backup_dir=tmp_path / "backups")
    EvaCore.create(store, ManualClock(T0), right.audit_mac, "UTC")  # writes an encrypted row
    store.close()
    with sqlite3.connect(tmp_path / "eva.db") as conn:  # as an E0 database
        conn.execute("DELETE FROM settings WHERE key=?", (KEY_CHECK,))
    conn.close()
    wrong = KeyRing.load_or_create(tmp_path / "wrong-keys", FakeProtector())
    with pytest.raises(KeyMismatchError):
        open_store(tmp_path / "eva.db", wrong, backup_dir=tmp_path / "backups")
    with sqlite3.connect(tmp_path / "eva.db") as conn:
        recorded = conn.execute("SELECT 1 FROM settings WHERE key=?", (KEY_CHECK,)).fetchone()
    conn.close()
    assert recorded is None  # nothing learned from the wrong key
    reopened = open_store(tmp_path / "eva.db", right, backup_dir=tmp_path / "backups")
    reopened.close()
    with pytest.raises(KeyMismatchError):  # the right key is now on record
        open_store(tmp_path / "eva.db", wrong, backup_dir=tmp_path / "backups")


def test_a_new_key_is_forced_to_disk_before_it_is_trusted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A power cut just after first run must not lose the only copy of the key.
    import os

    synced: list[int] = []
    real = os.fsync
    monkeypatch.setattr(os, "fsync", lambda fd: (synced.append(fd), real(fd))[1])
    KeyRing.load_or_create(tmp_path / "keys", FakeProtector())
    assert synced
