"""A software stand-in for the owner and Windows Hello. It has a real RSA key, so the core's
signature checks are real; only the prompt and the security chip are missing."""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from eva.core.application import (
    NEW_RECOVERY_CODE,
    EvaCore,
    HelloReply,
    HelloStatus,
    Proof,
    Protected,
)
from eva.core.clock import ManualClock
from eva.infra.security.recovery import AttemptLimiter, FileRecoveryVault
from tests.helpers import T0, ZONE, Env, FakeProtector, make_env

_KEYS: list[rsa.RSAPrivateKey] = []


def rsa_key(index: int = 0) -> rsa.RSAPrivateKey:
    """Making a key is slow, so tests share a few."""
    while len(_KEYS) <= index:
        _KEYS.append(rsa.generate_private_key(65537, 2048))
    return _KEYS[index]


def public_bytes(key: rsa.RSAPrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )


def sign(message: bytes, key: rsa.RSAPrivateKey | None = None) -> bytes:
    return (key or rsa_key()).sign(message, padding.PKCS1v15(), hashes.SHA256())


@dataclass
class FakeHello:
    """Implements OwnerVerifier. Answers at once, or, with ``hold``, when the test says so."""

    answer: HelloStatus = HelloStatus.OK
    hold: bool = False
    ready: bool = True
    keys: dict[str, rsa.RSAPrivateKey] = field(default_factory=dict)
    prompts: list[str] = field(default_factory=list)
    waiting: list[Callable[[], None]] = field(default_factory=list)
    windows: list[int] = field(default_factory=list)
    next_key: int = 0

    @property
    def busy(self) -> bool:
        return bool(self.waiting)

    def available(self) -> bool:
        return self.ready

    def create(self, name: str, window: int, done: Callable[[HelloReply], None]) -> None:
        def reply() -> None:
            if self.answer is not HelloStatus.OK:
                done(HelloReply(self.answer))
                return
            self.keys[name] = rsa_key(self.next_key)
            self.next_key += 1
            done(HelloReply(HelloStatus.OK, public_bytes(self.keys[name])))

        self._prompt("create", window, reply)

    def sign(
        self, name: str, message: bytes, window: int, done: Callable[[HelloReply], None]
    ) -> None:
        def reply() -> None:
            key = self.keys.get(name)
            if key is None:
                done(HelloReply(HelloStatus.NOT_FOUND))
            elif self.answer is not HelloStatus.OK:
                done(HelloReply(self.answer))
            else:
                done(HelloReply(HelloStatus.OK, sign(message, key)))

        self._prompt("sign", window, reply)

    def forget(self, name: str) -> None:
        self.keys.pop(name, None)

    def _prompt(self, kind: str, window: int, reply: Callable[[], None]) -> None:
        self.prompts.append(kind)
        self.windows.append(window)
        if self.hold:
            self.waiting.append(reply)
        else:
            reply()

    def answer_now(self) -> None:
        """The owner deals with the oldest prompt that is still open."""
        self.waiting.pop(0)()


CREDENTIAL = "Eva.Test.Owner"


def vault_for(env: Env, clock: ManualClock) -> FileRecoveryVault:
    keys = env.data_dir / "keys"
    return FileRecoveryVault(
        env.store, env.keyring, keys, FakeProtector(), AttemptLimiter(keys, clock)
    )


def core_for(env: Env, clock: ManualClock) -> EvaCore:
    return EvaCore.create(
        env.store, clock, env.keyring.audit_mac, ZONE, vault=vault_for(env, clock)
    )


def enrol(core: EvaCore, key: rsa.RSAPrivateKey | None = None, name: str = CREDENTIAL) -> None:
    key = key or rsa_key()
    core.begin_enrolment()
    challenge = core.enrolment_challenge(public_bytes(key))
    core.finish_enrolment(
        name, public_bytes(key), Proof(challenge.id, sign(challenge.message, key))
    )


def proof_for(core: EvaCore, action: Protected, key: rsa.RSAPrivateKey | None = None) -> Proof:
    challenge = core.ask_owner(action)
    return Proof(challenge.id, sign(challenge.message, key))


@dataclass
class Owned:
    env: Env
    clock: ManualClock
    core: EvaCore
    code: str

    def proof(self, action: Protected) -> Proof:
        return proof_for(self.core, action)


def owned(tmp_path: Path, *, code: bool = True) -> Owned:
    """A normal folder with an owner, open, and with a confirmed recovery code."""
    env, clock = make_env(tmp_path, demo=False), ManualClock(T0)
    core = core_for(env, clock)
    core.startup()
    enrol(core)
    text = ""
    if code:
        text = core.new_recovery_code()
        core.confirm_recovery_code(text, proof_for(core, NEW_RECOVERY_CODE))
    return Owned(env, clock, core, text)


def token() -> str:
    return secrets.token_hex(4)
