"""Whose voice it is: other voices aren't answered, nor is whatever can't be checked."""

from __future__ import annotations

import random
from array import array
from collections.abc import Callable

import pytest

from eva.core.voice.owner import (
    LEVELS,
    OwnerFilter,
    Print,
    VoiceProfile,
    fits,
    likeness,
    seconds,
    unit,
)
from eva.core.voice.ports import RATE, VoiceError, VoiceProblem
from eva.infra.speech.speakers import SpeakerPrints

PCM = b"\0\0" * RATE * 2


def voice(seed: int, wobble: float = 0.0, take: int = 0) -> Print:
    mine, noise = random.Random(seed), random.Random(seed * 1000 + take)
    return unit([mine.gauss(0, 1) + noise.gauss(0, wobble) for _ in range(256)])


class Model:
    name = "m"

    def __init__(self, one: Print | VoiceError) -> None:
        self.one = one

    def print_of(self, pcm: bytes, canceled: Callable[[], bool]) -> Print:
        if isinstance(self.one, VoiceError):
            raise self.one
        return self.one


def profile(model: str = "m") -> VoiceProfile:
    return VoiceProfile(model, tuple(voice(1, 0.6, n) for n in range(5)))


def heard(one: Print | VoiceError, level: int = 3, pcm: bytes = PCM, **known: bool) -> bool:
    return OwnerFilter(Model(one), profile(), level).is_owner(pcm, lambda: False, **known)


def test_the_owner_passes_and_others_dont() -> None:
    assert heard(voice(1, 0.6, 9))
    assert not any(heard(voice(n)) for n in range(2, 40))


@pytest.mark.parametrize(
    "made",
    [
        OwnerFilter(None, profile()),
        OwnerFilter(Model(voice(1)), None),
        OwnerFilter(Model(voice(1)), profile("another model")),
        OwnerFilter(Model(voice(1)), VoiceProfile("m", ())),
        OwnerFilter(Model(voice(1)[:200]), profile()),
        OwnerFilter(Model(VoiceError(VoiceProblem.FAILED)), profile()),
        OwnerFilter(Model((float("nan"),) * 256), profile()),
        OwnerFilter(Model((0.0,) * 256), profile()),
    ],
)
def test_what_cant_be_checked_is_a_stranger(made: OwnerFilter) -> None:
    assert not made.is_owner(PCM, lambda: False)


def between(share: float) -> Print:
    """A voice that is this much like the owner's."""
    middle = unit([sum(c) for c in zip(*profile().prints, strict=True)])
    other = voice(7)
    along = sum(a * b for a, b in zip(middle, other, strict=True))
    across = unit([b - along * a for a, b in zip(middle, other, strict=True)])
    rest = (1 - share**2) ** 0.5
    return tuple(share * a + rest * b for a, b in zip(middle, across, strict=True))


@pytest.mark.parametrize("level", LEVELS)
def test_each_level_has_its_own_measure(level: int) -> None:
    assert likeness(profile().prints, between(0.42)) == pytest.approx(0.42)
    assert heard(between(LEVELS[level] + 0.01), level)
    assert not heard(between(LEVELS[level] - 0.01), level)
    assert list(LEVELS.values()) == sorted(LEVELS.values())


def test_a_short_word_is_judged_less_strictly_only_after_the_owner_was_recognised() -> None:
    short = b"\0\0" * (RATE // 2)
    assert not heard(between(0.33), pcm=short)
    assert heard(between(0.33), pcm=short, known=True)
    assert not heard(between(0.33), known=True)  # a long one is as strict as ever
    assert not heard(between(0.29), 1, pcm=short, known=True)


def test_a_sample_must_be_the_same_voice() -> None:
    assert fits((), voice(3))
    assert fits(profile().prints, voice(1, 0.6, 9))
    assert not fits(profile().prints, voice(3))


class Changing(Model):
    """The owner for some pieces, somebody else for the others."""

    def __init__(self, *who: Print) -> None:
        super().__init__(who[0])
        self.who, self.lengths = list(who), []

    def print_of(self, pcm: bytes, canceled: Callable[[], bool]) -> Print:
        self.lengths.append(seconds(pcm))
        return self.who.pop(0)


@pytest.mark.parametrize("stranger_at", [0, 1, 2, None])
def test_a_long_sentence_is_checked_to_its_end(stranger_at: int | None) -> None:
    owner = profile().prints[0]
    who = [voice(99) if i == stranger_at else owner for i in range(3)]
    model = Changing(*who)
    twenty = b"\0\0" * RATE * 20
    assert OwnerFilter(model, profile()).is_owner(twenty, lambda: False) is (stranger_at is None)
    assert set(model.lengths) == {8.0}  # no short rest is judged by itself


def test_the_model_s_numbers_are_brought_to_one_size() -> None:
    """The real model gives numbers above 1, which a saved profile may not have."""

    class Host:
        def ask(self, _what: object, _pcm: bytes, _canceled: object) -> tuple[None, bytes]:
            return None, array("f", [3.0, -4.0]).tobytes()

    made = SpeakerPrints(Host()).print_of(PCM, lambda: False)  # type: ignore[arg-type]
    assert made == pytest.approx((0.6, -0.8))
