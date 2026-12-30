"""The owner's voice profile: numbers made from a few sentences, kept encrypted on this PC.

The recordings themselves are never stored. Making, replacing and deleting a profile needs the
owner's proof, and so does switching the filter off or making it less strict: a stranger at the
keyboard mustn't be able to let another voice in.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from datetime import datetime

from eva.core.canonical import content_digest
from eva.core.clock import Clock
from eva.core.domain.models import JsonValue
from eva.core.ports import Store, Tx
from eva.core.services.activity import ActivityRecorder
from eva.core.services.identity import Proof, Protected, Purpose
from eva.core.services.settings import OWNER_ONLY
from eva.core.voice.owner import SAMPLES, Print, VoiceProfile

PROFILE_KEY = "voice.profile"
_SIZES = range(64, 1025)  # how many numbers a print may have
DELETE_VOICE = Protected(Purpose.CHANGE_SECURITY, "delete_voice")


class ProfileError(ValueError):
    """These samples can't become a profile."""


def save_voice(profile: VoiceProfile) -> Protected:
    """The owner's proof is for exactly these samples."""
    return Protected(Purpose.CHANGE_SECURITY, "save_voice", content_digest(_to_json(profile)).hex())


def _to_json(profile: VoiceProfile) -> dict[str, JsonValue]:
    # Whole numbers: they come back exactly as they were signed.
    prints: list[JsonValue] = [[round(v * 1e6) for v in p] for p in profile.prints]
    return {"model": profile.model, "prints": prints}


def _from_json(raw: JsonValue) -> tuple[VoiceProfile, datetime] | None:
    if not isinstance(raw, dict):
        return None
    model, rows, made = raw.get("model"), raw.get("prints"), raw.get("made")
    if not (isinstance(model, str) and isinstance(rows, list) and isinstance(made, str)):
        return None
    prints: list[Print] = []
    for row in rows:
        if not isinstance(row, list) or len(row) not in _SIZES:
            return None
        values = [v / 1e6 for v in row if type(v) is int]
        if len(values) != len(row):
            return None
        prints.append(tuple(values))
    try:
        return (VoiceProfile(model, tuple(prints)), datetime.fromisoformat(made))
    except ValueError:
        return None


class VoiceProfileService:
    def __init__(
        self,
        store: Store,
        clock: Clock,
        recorder: ActivityRecorder,
        guard: Callable[[], None],
        authorize: Callable[[Protected, Proof | None], None],
    ) -> None:
        self._store, self._clock, self._recorder = store, clock, recorder
        self._guard, self._authorize = guard, authorize

    def _read(self) -> tuple[VoiceProfile, datetime] | None:
        self._guard()
        with self._store.transaction() as tx:
            return _from_json(tx.get_private_setting(PROFILE_KEY))

    def profile(self) -> VoiceProfile | None:
        found = self._read()
        return found[0] if found else None

    def made(self) -> datetime | None:
        found = self._read()
        return found[1] if found else None

    def save(self, profile: VoiceProfile, proof: Proof | None = None) -> None:
        self._guard()
        sizes = {len(p) for p in profile.prints}
        if (
            len(profile.prints) != SAMPLES
            or len(sizes) != 1
            or not sizes <= set(_SIZES)
            or not all(math.isfinite(v) and abs(v) <= 1.0001 for p in profile.prints for v in p)
        ):
            raise ProfileError
        self._authorize(save_voice(profile), proof)
        now = self._clock.now()
        value = {**_to_json(profile), "made": now.isoformat()}
        with self._store.transaction() as tx:
            tx.set_private_setting(PROFILE_KEY, value)
            self._recorder.record(tx, now, "security", action_type="voice.profile_saved")

    def delete(self, proof: Proof | None = None) -> None:
        """The filter goes off with it: without a profile it would answer nobody."""
        self._guard()
        self._authorize(DELETE_VOICE, proof)
        with self._store.transaction() as tx:
            tx.set_private_setting(PROFILE_KEY, None)
            switch_off(tx)
            self._recorder.record(
                tx, self._clock.now(), "security", action_type="voice.profile_deleted"
            )


def switch_off(tx: Tx) -> None:
    tx.set_setting(OWNER_ONLY, False)
