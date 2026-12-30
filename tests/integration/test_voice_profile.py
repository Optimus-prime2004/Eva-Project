"""The voice profile is kept encrypted, needs the owner, and goes with the personal data."""

from __future__ import annotations

from pathlib import Path

import pytest

from eva.core.application import RESUME, EvaCore, LockedError, NotVerifiedError, setting_change
from eva.core.clock import ManualClock
from eva.core.services.settings import OWNER_LEVEL, OWNER_ONLY
from eva.core.services.voice_profile import DELETE_VOICE, ProfileError, save_voice
from eva.core.voice.owner import VoiceProfile
from tests.helpers import T0, ZONE, Env, make_env
from tests.owner import Owned, owned

PRINTS = tuple(tuple(((n * 7 + i) % 11 - 5) / 50 for i in range(256)) for n in range(5))
PROFILE = VoiceProfile("m", PRINTS)


def make_core(env: Env) -> EvaCore:
    return EvaCore.create(env.store, ManualClock(T0), env.keyring.audit_mac, ZONE)


@pytest.fixture
def core(tmp_path: Path) -> EvaCore:
    return make_core(make_env(tmp_path))


def test_it_comes_back_as_it_was(core: EvaCore) -> None:
    assert core.voice_profile.profile() is None
    core.voice_profile.save(PROFILE)
    found = core.voice_profile.profile()
    assert found is not None and found.model == "m"
    assert all(a == pytest.approx(b, abs=1e-6) for a, b in zip(found.prints, PRINTS, strict=True))
    assert core.voice_profile.made() == core.now()


@pytest.mark.parametrize(
    "prints",
    [
        PRINTS[:4],
        (*PRINTS[:4], PRINTS[4][:100]),
        (*PRINTS[:4], (float("nan"),) * 256),
        (*PRINTS[:4], (float("inf"),) * 256),
        tuple(p[:8] for p in PRINTS),
    ],
)
def test_broken_samples_are_refused(core: EvaCore, prints: tuple[tuple[float, ...], ...]) -> None:
    with pytest.raises(ProfileError):
        core.voice_profile.save(VoiceProfile("m", prints))
    assert core.voice_profile.profile() is None


def test_it_is_closed_while_locked(core: EvaCore) -> None:
    core.voice_profile.save(PROFILE)
    core.lock()
    for use in (
        core.voice_profile.profile,
        core.voice_profile.made,
        core.voice_profile.delete,
        lambda: core.voice_profile.save(PROFILE),
    ):
        with pytest.raises(LockedError):
            use()


def test_clearing_personal_data_takes_it_along_and_switches_the_filter_off(core: EvaCore) -> None:
    core.voice_profile.save(PROFILE)
    core.settings.set(OWNER_ONLY, True)
    assert core.clear_personal_data().complete
    assert core.voice_profile.profile() is None
    assert core.settings.get(OWNER_ONLY) is False


def test_deleting_it_switches_the_filter_off(core: EvaCore) -> None:
    core.voice_profile.save(PROFILE)
    core.settings.set(OWNER_ONLY, True)
    core.voice_profile.delete()
    assert core.voice_profile.profile() is None
    assert core.settings.get(OWNER_ONLY) is False


def test_the_numbers_are_not_readable_in_the_file(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    core = make_core(env)
    core.voice_profile.save(PROFILE)
    env.store.close()
    raw = b"".join(f.read_bytes() for f in tmp_path.rglob("*") if f.is_file())
    assert b"-100000" not in raw and b'"prints"' not in raw


def test_the_proof_is_for_exactly_these_samples() -> None:
    other = VoiceProfile("m", (*PRINTS[:4], PRINTS[0]))
    assert save_voice(PROFILE) == save_voice(VoiceProfile("m", PRINTS)) != save_voice(other)


def test_only_loosening_the_filter_needs_the_owner(core: EvaCore) -> None:
    sensitive = core.settings.is_sensitive
    assert not sensitive(OWNER_ONLY, True)
    assert not sensitive(OWNER_LEVEL, 1)  # it is off
    core.settings.set(OWNER_ONLY, True)
    assert sensitive(OWNER_ONLY, False)
    assert sensitive(OWNER_LEVEL, 2)
    assert not sensitive(OWNER_LEVEL, 3) and not sensitive(OWNER_LEVEL, 5)


@pytest.fixture
def own(tmp_path: Path) -> Owned:
    return owned(tmp_path)


def test_making_loosening_and_deleting_need_the_owners_proof(own: Owned) -> None:
    core = own.core
    other = VoiceProfile("m", (*PRINTS[:4], PRINTS[0]))
    for proof in (None, own.proof(RESUME), own.proof(save_voice(other))):
        with pytest.raises(NotVerifiedError):
            core.voice_profile.save(PROFILE, proof)
    assert core.voice_profile.profile() is None
    core.voice_profile.save(PROFILE, own.proof(save_voice(PROFILE)))
    core.settings.set(OWNER_ONLY, True)
    for key, value in ((OWNER_ONLY, False), (OWNER_LEVEL, 1)):
        with pytest.raises(NotVerifiedError):
            core.settings.set(key, value)
        with pytest.raises(NotVerifiedError):
            core.settings.set(key, value, own.proof(DELETE_VOICE))
    with pytest.raises(NotVerifiedError):
        core.voice_profile.delete(own.proof(setting_change(OWNER_ONLY, False)))
    assert core.voice_profile.profile() is not None and core.settings.get(OWNER_ONLY) is True
    core.settings.set(OWNER_LEVEL, 2, own.proof(setting_change(OWNER_LEVEL, 2)))
    core.voice_profile.delete(own.proof(DELETE_VOICE))
    assert core.voice_profile.profile() is None
