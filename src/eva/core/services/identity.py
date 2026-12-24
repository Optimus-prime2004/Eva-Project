"""Who may approve, unlock and change security: the owner, proved by a Windows Hello signature.

The core makes a one-time challenge that names exactly what is being allowed. Windows signs it
only after the owner answers its prompt, and the core checks that signature itself, against the
public key stored when Hello was set up. What the Windows adapter or a screen claims never counts.

A data folder is normal or demo. Only a sealed mark, written while the folder is still empty,
makes it demo; a folder without a valid mark is normal, and there the demo path does not exist.
"""

from __future__ import annotations

import hmac
import json
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from eva.core.audit.events import MacFn
from eva.core.canonical import CanonicalError, canonical_json, content_digest
from eva.core.clock import Clock
from eva.core.domain.models import (
    ActionRequest,
    Approval,
    ApprovalMethod,
    Credential,
    JsonValue,
)
from eva.core.ids import new_id
from eva.core.ports import RecoveryVault, Store, Tx
from eva.core.services.activity import ActivityRecorder
from eva.core.timeutil import utc_iso

KIND_KEY = "folder.kind"
OWNER_KEY = "identity.owner"
CHALLENGE_TTL = timedelta(seconds=120)
ENROL_WITHIN = 5 * 60  # seconds, from being verified to creating the new credential
MIN_KEY_BITS = 2048
_KIND_CONTEXT = b"eva:v1:folder-kind:"
_OWNER_CONTEXT = b"eva:v1:owner:"
_CREDENTIAL_CONTEXT = b"eva:v1:credential:"
_DEMO = b"demo"


class Purpose(StrEnum):
    APPROVE = "approve"
    UNLOCK = "unlock"
    RESUME = "resume"
    CHANGE_IDENTITY = "change_identity"
    CHANGE_SECURITY = "change_security"
    ERASE = "erase"


@dataclass(frozen=True)
class Protected:
    """One thing that needs the owner. ``detail`` holds everything that must not change between
    asking and doing, such as a setting's new value or a request's content digest."""

    purpose: Purpose
    subject: str
    detail: JsonValue = None
    request_id: str = ""


UNLOCK = Protected(Purpose.UNLOCK, "unlock")
RESUME = Protected(Purpose.RESUME, "resume")
CLEAR_PERSONAL = Protected(Purpose.ERASE, "clear_personal")
DELETE_HISTORY = Protected(Purpose.ERASE, "delete_history")
DELETE_REMINDERS = Protected(Purpose.ERASE, "delete_reminders")
FACTORY_RESET = Protected(Purpose.ERASE, "factory_reset")
CONFIRM_CLOCK = Protected(Purpose.ERASE, "confirm_clock")
LEAVE_PRIVATE = Protected(Purpose.CHANGE_SECURITY, "leave_private")
LEAVE_LOCKDOWN = Protected(Purpose.CHANGE_SECURITY, "leave_lockdown")
NEW_RECOVERY_CODE = Protected(Purpose.CHANGE_IDENTITY, "recovery_code")
ENROL_AGAIN = Protected(Purpose.CHANGE_IDENTITY, "enrol_again")


def approval_of(request_id: str, digest: bytes) -> Protected:
    return Protected(Purpose.APPROVE, "request", digest.hex(), request_id)


def setting_change(key: str, value: JsonValue) -> Protected:
    return Protected(Purpose.CHANGE_SECURITY, "setting", {"key": key, "value": value})


def _enrolment(public_key: bytes) -> Protected:
    return Protected(Purpose.CHANGE_IDENTITY, "enrol", public_key.hex())


@dataclass(frozen=True)
class Challenge:
    """What Windows is asked to sign. ``message`` is SHA-256 over every other field."""

    id: str
    record: dict[str, JsonValue]

    @property
    def message(self) -> bytes:
        return content_digest(self.record)


@dataclass(frozen=True)
class Proof:
    challenge_id: str
    signature: bytes


class NotVerifiedError(PermissionError):
    """The owner was not verified for this. ``code`` says why; nothing was changed."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class IdentityState(StrEnum):
    DEMO = "demo"
    NOT_SET_UP = "not_set_up"
    UNFINISHED = "unfinished"  # Windows Hello is set up, but no recovery code is confirmed
    READY = "ready"
    DAMAGED = "damaged"  # a mark or the credential was removed or changed: recovery only


# -- signatures and seals -------------------------------------------------------------------


def _rsa_key(public_key: bytes) -> rsa.RSAPublicKey | None:
    try:
        key = serialization.load_der_public_key(public_key)
    except ValueError, UnsupportedAlgorithm:
        return None
    return key if isinstance(key, rsa.RSAPublicKey) and key.key_size >= MIN_KEY_BITS else None


def signature_ok(public_key: bytes, message: bytes, signature: bytes) -> bool:
    """RSA PKCS#1 v1.5 with SHA-256, the format Windows Hello was measured to use, only."""
    key = _rsa_key(public_key)
    if key is None:
        return False
    try:
        key.verify(signature, message, padding.PKCS1v15(), hashes.SHA256())
    except InvalidSignature:
        return False
    return True


def _sealed(value: str, context: bytes, mac: MacFn) -> dict[str, JsonValue]:
    return {"value": value, "tag": mac(context + value.encode()).hex()}


def _unseal(raw: JsonValue, context: bytes, mac: MacFn) -> str | None:
    if not isinstance(raw, dict):
        return None
    value, tag = raw.get("value"), raw.get("tag")
    if not isinstance(value, str) or not isinstance(tag, str):
        return None
    good = hmac.compare_digest(tag.encode(), mac(context + value.encode()).hex().encode())
    return value if good else None


def is_demo_mark(raw: JsonValue, mac: MacFn) -> bool:
    return _unseal(raw, _KIND_CONTEXT, mac) == _DEMO.decode()


def demo_mark(mac: MacFn) -> dict[str, JsonValue]:
    return _sealed(_DEMO.decode(), _KIND_CONTEXT, mac)


def credential_mac(credential: Credential, mac: MacFn) -> bytes:
    revoked = credential.revoked_at
    return mac(
        _CREDENTIAL_CONTEXT
        + canonical_json(
            {
                "id": credential.id,
                "kind": credential.kind,
                "name": credential.name,
                "public_key": credential.public_key.hex(),
                "created_at": utc_iso(credential.created_at),
                "revoked_at": None if revoked is None else utc_iso(revoked),
            }
        )
    )


def reseal_identity(tx: Tx, old: MacFn, new: MacFn) -> None:
    """Carry the marks and credentials over to a new data key. One that was not genuine under
    the old key is left as it is, so it is not genuine under the new one either."""
    for key, context in ((KIND_KEY, _KIND_CONTEXT), (OWNER_KEY, _OWNER_CONTEXT)):
        value = _unseal(tx.get_setting(key), context, old)
        if value is not None:
            tx.set_setting(key, _sealed(value, context, new))
    for credential, tag in tx.credentials():
        if hmac.compare_digest(tag, credential_mac(credential, old)):
            tx.set_credential_mac(credential.id, credential_mac(credential, new))


# -- the service ----------------------------------------------------------------------------


@dataclass(frozen=True)
class _Open:
    challenge: Challenge
    deadline: float  # monotonic, so setting the PC's clock back can't extend it
    expires_at: datetime


class IdentityService:
    def __init__(
        self,
        store: Store,
        clock: Clock,
        mac: MacFn,
        recorder: ActivityRecorder,
        device_id: str,
        vault: RecoveryVault | None,
    ) -> None:
        self._store = store
        self._clock = clock
        self._mac = mac
        self._recorder = recorder
        self._device_id = device_id
        self._vault = vault
        self._open: dict[str, _Open] = {}
        # Until when the owner, just verified by Hello or by the code, may enrol again. Monotonic.
        self._enrol_until: float | None = None
        # The set-up under way, until when it may finish. Locks, pauses and closing it end it.
        self._attempt_until: float | None = None
        with store.transaction() as tx:
            self._demo = is_demo_mark(tx.get_setting(KIND_KEY), mac)
        self._credential: Credential | None = None
        self._state = IdentityState.DAMAGED
        self.refresh()

    # -- state ------------------------------------------------------------------------------

    @property
    def demo(self) -> bool:
        return self._demo

    @property
    def state(self) -> IdentityState:
        return self._state

    @property
    def credential(self) -> Credential | None:
        return self._credential

    @property
    def may_enrol(self) -> bool:
        if self._state is IdentityState.NOT_SET_UP:
            return True
        return self._enrol_until is not None and self._clock.monotonic() < self._enrol_until

    def refresh(self) -> IdentityState:
        """Read the state again. Anything that does not add up is DAMAGED, never "not set up":
        otherwise removing a mark would let someone else enrol."""
        if self._demo:
            self._state = IdentityState.DEMO
            return self._state
        with self._store.transaction() as tx:
            raw = tx.get_setting(OWNER_KEY)
            rows = tx.credentials()
        has_code = self._vault is not None and self._vault.exists()
        owner = _unseal(raw, _OWNER_CONTEXT, self._mac)
        self._credential = next(
            (
                c
                for c, tag in rows
                if c.id == owner
                and c.revoked_at is None
                and hmac.compare_digest(tag, credential_mac(c, self._mac))
            ),
            None,
        )
        if self._credential is not None:
            self._state = IdentityState.READY if has_code else IdentityState.UNFINISHED
        elif raw is None and not rows and not has_code:
            self._state = IdentityState.NOT_SET_UP
        else:
            self._state = IdentityState.DAMAGED
        return self._state

    def code_saved(self) -> None:
        """The first recovery code is saved and counts, whatever reading the state again says."""
        if self._credential is not None:
            self._state = IdentityState.READY

    # -- challenges -------------------------------------------------------------------------

    def ask(self, action: Protected, *, lifetime: timedelta = CHALLENGE_TTL) -> Challenge:
        if self._credential is None:
            raise NotVerifiedError(
                "setup_needed" if self._state is IdentityState.NOT_SET_UP else "recovery_needed"
            )
        return self._issue(action, lifetime)

    def _issue(self, action: Protected, lifetime: timedelta) -> Challenge:
        now, mono = self._clock.now(), self._clock.monotonic()
        lifetime = min(lifetime, CHALLENGE_TTL)
        expires = now + lifetime
        challenge = Challenge(
            new_id(),
            {
                "v": 1,
                "purpose": action.purpose.value,
                "subject": action.subject,
                "detail": content_digest(action.detail).hex(),
                "request_id": action.request_id,
                "device_id": self._device_id,
                "nonce": secrets.token_hex(32),
                "expires_at": utc_iso(expires),
            },
        )
        self._open = {
            key: o for key, o in self._open.items() if mono < o.deadline and now < o.expires_at
        }
        self._open[challenge.id] = _Open(challenge, mono + lifetime.total_seconds(), expires)
        return challenge

    def verify(self, proof: Proof | None, action: Protected) -> bytes:
        """Check a proof for exactly this action and use it up, whatever the result. Returns the
        evidence to keep, or raises."""
        credential = self._credential
        if credential is None or proof is None:
            if proof is not None:
                self._open.pop(proof.challenge_id, None)
            raise NotVerifiedError("not_verified")
        return self._verify(proof, action, credential)

    def _verify(self, proof: Proof, action: Protected, credential: Credential) -> bytes:
        found = self._open.pop(proof.challenge_id, None)
        if found is None:
            raise NotVerifiedError("not_verified")
        now, mono = self._clock.now(), self._clock.monotonic()
        if mono >= found.deadline or now >= found.expires_at:
            raise NotVerifiedError("verification_expired")
        record = found.challenge.record
        if not _names(record, action, self._device_id):
            raise NotVerifiedError("not_verified")
        if not signature_ok(credential.public_key, found.challenge.message, proof.signature):
            raise NotVerifiedError("not_verified")
        return canonical_json(
            {
                "challenge": record,
                "credential": credential.id,
                "signature": proof.signature.hex(),
            }
        )

    def cancel_all(self) -> None:
        """Pause, Stop, Lock and a Windows lock: a signature that arrives later is useless."""
        self._open.clear()
        self.end_enrolment()

    def cancel_request(self, request_id: str) -> None:
        self._open = {
            key: o
            for key, o in self._open.items()
            if o.challenge.record["request_id"] != request_id
        }

    def authentic(self, approval: Approval, request: ActionRequest) -> bool:
        """Checked again just before an approved request runs, from what was stored: a row put
        into the database is not an approval."""
        if self._demo:
            return approval.method is ApprovalMethod.LOCAL_DEMO
        if approval.method is not ApprovalMethod.WINDOWS_HELLO or approval.evidence is None:
            return False
        credential = self._credential
        try:
            kept = json.loads(approval.evidence)
            record = kept["challenge"]
            message = content_digest(record)
            signature = bytes.fromhex(kept["signature"])
            named = kept["credential"]
        except ValueError, KeyError, TypeError, CanonicalError:
            return False
        return (
            credential is not None
            and named == credential.id
            and _names(record, approval_of(request.id, request.content_digest), self._device_id)
            and signature_ok(credential.public_key, message, signature)
        )

    # -- setting up ---------------------------------------------------------------------------

    def allow_enrolment(self) -> None:
        """The owner was verified, by Hello or by the recovery code, to replace the credential."""
        self._enrol_until = self._clock.monotonic() + ENROL_WITHIN

    def end_enrolment(self) -> None:
        self._enrol_until = self._attempt_until = None

    def begin_enrolment(self) -> None:
        """Start one attempt. A Windows prompt can't be taken back, so an answer that comes after
        this attempt was ended must find nothing to go on with, in a later attempt either."""
        self._require_leave()
        self._open = {
            key: o for key, o in self._open.items() if o.challenge.record["subject"] != "enrol"
        }
        self._attempt_until = self._clock.monotonic() + ENROL_WITHIN

    def _require_leave(self) -> None:
        if self._demo or not self.may_enrol:
            raise NotVerifiedError("enrol_ended" if self._enrol_until is None else "enrol_expired")

    def _require_attempt(self) -> None:
        self._require_leave()
        if self._attempt_until is None:
            raise NotVerifiedError("enrol_interrupted")
        if self._clock.monotonic() >= self._attempt_until:
            raise NotVerifiedError("enrol_expired")

    def enrolment_challenge(self, public_key: bytes) -> Challenge:
        self._require_attempt()
        if _rsa_key(public_key) is None:
            raise NotVerifiedError("bad_key")
        return self._issue(_enrolment(public_key), CHALLENGE_TTL)

    def finish_enrolment(
        self, name: str, public_key: bytes, proof: Proof, also: Callable[[Tx], None]
    ) -> None:
        """Record the new credential once it has signed a challenge, and do ``also`` with it, or
        neither."""
        self._require_attempt()
        now = self._clock.now()
        fresh = Credential(new_id(), "windows_hello", name, public_key, now)
        self._verify(proof, _enrolment(public_key), fresh)
        old = self._credential
        with self._store.transaction() as tx:
            for credential, _tag in tx.credentials():
                if credential.revoked_at is None:
                    gone = credential.revoked(now)
                    tx.revoke_credential(gone.id, now, credential_mac(gone, self._mac))
            tx.insert_credential(fresh, credential_mac(fresh, self._mac))
            tx.set_setting(OWNER_KEY, _sealed(fresh.id, _OWNER_CONTEXT, self._mac))
            action = "identity.enrolled" if old is None else "identity.replaced"
            self._recorder.record(tx, now, "security", action_type=action)
            also(tx)
        self.cancel_all()
        self.refresh()


def _names(record: object, action: Protected, device_id: str) -> bool:
    """Whether a challenge was made for exactly this action, on this installation."""
    if not isinstance(record, dict):
        return False
    wanted: dict[str, JsonValue] = {
        "v": 1,
        "purpose": action.purpose.value,
        "subject": action.subject,
        "detail": content_digest(action.detail).hex(),
        "request_id": action.request_id,
        "device_id": device_id,
    }
    return all(record.get(key) == value for key, value in wanted.items())


type Reseal = Callable[[Tx, MacFn, MacFn], None]
