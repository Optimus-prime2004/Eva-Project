"""Test-only helpers. Nothing here is importable from src/eva."""

from __future__ import annotations

import contextlib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from eva.core.canonical import canonical_json, content_digest
from eva.core.domain.models import (
    ActionRequest,
    Approval,
    ApprovalMethod,
    JsonValue,
    Origin,
    Preview,
    digest_material,
)
from eva.core.domain.states import RequestState
from eva.core.ids import new_id
from eva.infra.security.cipher import FieldCipher
from eva.infra.security.keyring import KeyRing
from eva.infra.storage.store import SqliteStore, open_store

T0 = datetime(2026, 12, 21, 6, 0, tzinfo=UTC)  # 11:30 Asia/Kolkata
ZONE = "Asia/Kolkata"
MARKER = "ZX-MARKER-7731"  # synthetic marker that must never appear outside encrypted fields


class FakeProtector:
    """Stands in for DPAPI on non-Windows test paths. Obviously not protection."""

    def protect(self, data: bytes) -> bytes:
        return b"FAKE" + data

    def unprotect(self, blob: bytes) -> bytes:
        if not blob.startswith(b"FAKE"):
            raise ValueError("not a fake blob")
        return blob[4:]


@dataclass
class Env:
    store: SqliteStore
    keyring: KeyRing
    data_dir: Path
    demo: bool = True


OPEN_STORES: list[SqliteStore] = []


def make_env(tmp_path: Path, *, demo: bool = True) -> Env:
    """A synthetic data folder. Most tests use a demo folder, where approving needs no proof;
    everything about the owner's proof is tested on a normal one (tests/owner.py)."""
    keyring = KeyRing.load_or_create(tmp_path / "keys", FakeProtector())
    store = open_store(tmp_path / "eva.db", keyring, backup_dir=tmp_path / "backups", demo=demo)
    OPEN_STORES.append(store)
    return Env(store, keyring, tmp_path, demo)


def close_all_stores() -> None:
    while OPEN_STORES:
        store = OPEN_STORES.pop()
        with contextlib.suppress(Exception):  # already closed is fine in teardown
            store.close()


def reopen(env: Env) -> Env:
    env.store.close()
    return make_env(env.data_dir, demo=env.demo)


def make_request(
    device_id: str,
    *,
    text: str = "Call the bank",
    state: RequestState = RequestState.PENDING_APPROVAL,
    created: datetime = T0,
    ttl: int = 120,
) -> ActionRequest:
    rid = new_id()
    params = {"text": text, "due_at_utc": "2026-12-21T11:30:00.000000Z", "zone": ZONE}
    expires = created + timedelta(seconds=ttl)
    material = digest_material(
        request_id=rid,
        session_id="S" * 26,
        origin=Origin.LOCAL_UI,
        device_id=device_id,
        action_type="reminder.create",
        action_version=1,
        params=params,
        resource_version=None,
        destination="this_pc",
        disclosure=(),
        cost=None,
        created_at=created,
        expires_at=expires,
    )
    return ActionRequest(
        id=rid,
        session_id="S" * 26,
        origin=Origin.LOCAL_UI,
        device_id=device_id,
        action_type="reminder.create",
        action_version=1,
        params=params,
        resource_version=None,
        destination="this_pc",
        disclosure=(),
        cost=None,
        content_digest=content_digest(material),
        preview=Preview("Create a reminder?", (("Reminder", text),)),
        state=state,
        state_version=0,
        created_at=created,
        expires_at=expires,
    )


def tamper_params(env: Env, request_id: str, params: Mapping[str, JsonValue]) -> None:
    """Simulate someone with the data key rewriting a stored request's parameters."""
    cipher = FieldCipher(env.keyring.field_key)
    blob = cipher.encrypt(
        canonical_json(dict(params)), f"eva:v1:action_requests:params_enc:{request_id}"
    )
    env.store.connection.execute(
        "UPDATE action_requests SET params_enc=? WHERE id=?", (blob, request_id)
    )


def is_demo(approval: Approval, _request: ActionRequest) -> bool:
    """What a demo folder accepts as a genuine approval."""
    return approval.method is ApprovalMethod.LOCAL_DEMO
