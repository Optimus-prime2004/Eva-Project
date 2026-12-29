"""Two claps, and knowing when somebody has finished speaking. All sound here is made up."""

from __future__ import annotations

import math
import random
from array import array
from collections.abc import Callable

import pytest

from eva.core.voice.claps import Clap, ClapDetector, ClapSettings, suggest
from eva.core.voice.ports import RATE
from eva.core.voice.turns import Event, Room, TurnTaker

PIECE = RATE // 20 * 2  # what the microphone hands over: 50 ms


def silence(seconds: float, noise: float = 25, seed: int = 1) -> list[float]:
    rng = random.Random(seed)
    return [rng.gauss(0, noise) for _ in range(int(seconds * RATE))]


def burst(peak: float, decay: float, low: float = 0.0, seed: int = 3) -> list[float]:
    """Noise that dies away in ``decay`` seconds. ``low``: 0 bright, towards 1 dull."""
    rng, last, out = random.Random(seed), 0.0, []
    for n in range(int(decay * 6 * RATE)):
        last = low * last + (1 - low) * rng.uniform(-1, 1)
        out.append(last * peak * math.exp(-n / (decay * RATE)))
    top = max(abs(v) for v in out)
    return [v * peak / top for v in out]


def tone(seconds: float, peak: float, pitch: float = 220) -> list[float]:
    size = int(seconds * RATE)
    return [
        peak
        * math.sin(2 * math.pi * pitch * n / RATE)
        * min(1.0, n / 800, (size - n) / 800)
        * (0.6 + 0.4 * math.sin(2 * math.pi * 4 * n / RATE))
        for n in range(size)
    ]


def mixed(length: float, *parts: tuple[float, list[float]], noise: float = 25) -> bytes:
    whole = silence(length, noise)
    for at, sound in parts:
        start = int(at * RATE)
        for i, value in enumerate(sound[: len(whole) - start]):
            whole[start + i] += value
    return array("h", [max(-32768, min(32767, int(v))) for v in whole]).tobytes()


def count(detector: ClapDetector, pcm: bytes, piece: int = PIECE) -> int:
    return sum(detector.feed(pcm[i : i + piece]) for i in range(0, len(pcm), piece))


def clap(peak: float = 14_000, seed: int = 3) -> list[float]:
    return burst(peak, 0.008, 0.35, seed)


def test_two_claps_activate_once() -> None:
    sound = mixed(3, (1.0, clap()), (1.4, clap(12_000, 5)))
    assert count(ClapDetector(), sound) == 1


@pytest.mark.parametrize("piece", [320, 1600, 3200, 7001 * 2])
def test_the_size_of_the_pieces_makes_no_difference(piece: int) -> None:
    sound = mixed(3, (1.0, clap()), (1.4, clap(12_000, 5)))
    assert count(ClapDetector(), sound, piece) == 1


@pytest.mark.parametrize(
    "claps",
    [
        (1.0,),  # one
        (1.0, 1.4, 1.8),  # three: applause, or something else
        (1.0, 2.6),  # too far apart
        (1.0, 1.06),  # an echo, not a second clap
        tuple(0.5 + 0.13 * i for i in range(12)),  # applause
    ],
)
def test_anything_but_two_claps_is_ignored(claps: tuple[float, ...]) -> None:
    sound = mixed(3.5, *((at, clap(seed=i + 3)) for i, at in enumerate(claps)))
    assert count(ClapDetector(), sound) == 0


def typing() -> bytes:
    rng = random.Random(7)
    keys = [
        (0.4 + i * 0.17 + rng.uniform(0, 0.06), burst(rng.uniform(900, 2600), 0.003, 0.1, i))
        for i in range(30)
    ]
    return mixed(6, *keys)


def two_keys() -> bytes:
    return mixed(3, (1.0, burst(2200, 0.003, 0.1, 1)), (1.3, burst(2000, 0.003, 0.1, 2)))


def doors() -> bytes:
    """Dull and loud, twice."""
    return mixed(4, (1.0, burst(20_000, 0.07, 0.97, 1)), (1.5, burst(18_000, 0.07, 0.97, 2)))


def talking() -> bytes:
    parts = [
        (0.3 + i * 0.4, tone(0.3, 7000, 140 + 30 * (i % 4)) + burst(2500, 0.01, 0.2, i))
        for i in range(12)
    ]
    return mixed(6, *parts)


def music() -> bytes:
    beat = [(0.2 + i * 0.5, burst(9000, 0.03, 0.5, i)) for i in range(11)]
    return mixed(6, (0.0, tone(6, 6000, 330)), (0.0, tone(6, 4000, 440)), *beat)


@pytest.mark.parametrize("sound", [typing, two_keys, doors, talking, music])
def test_ordinary_sounds_dont_activate(sound: Callable[[], bytes]) -> None:
    assert count(ClapDetector(), sound()) == 0


def test_a_steady_noise_doesnt_hide_the_claps() -> None:
    sound = mixed(4, (2.0, clap()), (2.4, clap(12_000, 5)), noise=250)
    assert count(ClapDetector(), sound) == 1


def test_sensitivity_and_interval_are_the_owners_choice() -> None:
    soft = mixed(3, (1.0, clap(3600)), (1.4, clap(3400, 5)))
    assert count(ClapDetector(ClapSettings(sensitivity=1)), soft) == 0
    assert count(ClapDetector(ClapSettings(sensitivity=5)), soft) == 1
    slow = mixed(4, (1.0, clap()), (1.8, clap(seed=5)))
    assert count(ClapDetector(ClapSettings(longest_gap=0.5)), slow) == 0
    assert count(ClapDetector(ClapSettings(longest_gap=1.0)), slow) == 1


def test_after_an_activation_it_rests_for_a_moment() -> None:
    again = ((1.0, clap()), (1.4, clap(seed=5)), (2.4, clap(seed=6)), (2.8, clap(seed=7)))
    assert count(ClapDetector(ClapSettings(cooldown=3.0)), mixed(5, *again)) == 1
    assert count(ClapDetector(ClapSettings(cooldown=0.2)), mixed(5, *again)) == 2


def test_what_eva_plays_itself_never_counts() -> None:
    detector = ClapDetector()
    first = mixed(1.3, (1.0, clap()))
    second = mixed(1.0, (0.1, clap(seed=5)))
    assert count(detector, first) == 0
    detector.reset()  # Eva starts to speak: what was heard until then is forgotten
    assert count(detector, second) == 0


def test_calibration_measures_the_claps_and_suggests_settings() -> None:
    detector = ClapDetector(ClapSettings(sensitivity=5))
    found: list[Clap] = []
    detector.on_clap = found.append
    count(detector, mixed(6, *((1.0 + i * 0.7, clap(5000, i)) for i in range(4))))
    assert len(found) == 4
    chosen = suggest(found)
    assert chosen is not None
    assert 0.7 < chosen.longest_gap <= 1.2
    assert count(ClapDetector(chosen), mixed(3, (1.0, clap(4500)), (1.7, clap(4500, 5)))) == 1
    assert suggest(found[:1]) is None


# -- the end of a sentence -------------------------------------------------------------------------


def events(taker: TurnTaker, pcm: bytes) -> list[tuple[Event, float]]:
    found = []
    for i in range(0, len(pcm), PIECE):
        event = taker.feed(pcm[i : i + PIECE])
        if event is not None:
            found.append((event, (i + PIECE) / 2 / RATE))
    return found


def test_a_sentence_ends_after_the_owners_silence() -> None:
    taker = TurnTaker(silence=0.8, wait=5)
    said = mixed(4, (0.6, tone(0.7, 6000)), (1.6, tone(0.5, 6000)))
    found = events(taker, said)
    assert [e for e, _ in found] == [Event.STARTED, Event.ENDED]
    assert 2.8 < found[1][1] < 3.2  # the pause of 0.3 s in between didn't end it
    sound = taker.take()
    assert 1.4 < len(sound) / 2 / RATE < 3.2
    assert taker.take() == b""  # nothing is kept


def test_nobody_speaks() -> None:
    assert [e for e, _ in events(TurnTaker(silence=0.8, wait=2), mixed(4))] == [Event.NOTHING]


def test_a_click_isnt_speech() -> None:
    taker = TurnTaker(silence=0.8, wait=2)
    assert [e for e, _ in events(taker, mixed(4, (0.5, clap())))] == [Event.NOTHING]


def test_a_loud_room_isnt_speech_and_speech_in_it_is_heard() -> None:
    assert [e for e, _ in events(TurnTaker(0.8, 2), mixed(4, noise=400))] == [Event.NOTHING]
    said = mixed(5, (1.0, tone(1.0, 7000)), noise=400)
    assert [e for e, _ in events(TurnTaker(0.8, 5), said)] == [Event.STARTED, Event.ENDED]


def test_talking_without_end_is_cut() -> None:
    taker = TurnTaker(silence=0.8, wait=2, most=3)
    found = events(taker, mixed(6, (0.3, tone(5.5, 6000))))
    assert found[1][0] is Event.ENDED
    assert found[1][1] < 3.6


def test_the_first_syllable_is_kept() -> None:
    taker = TurnTaker(silence=0.5, wait=5)
    events(taker, mixed(4, (2.0, tone(0.8, 6000))))
    values = array("h", taker.take())
    loud = next(i for i, v in enumerate(values) if abs(v) > 1500)
    assert loud / RATE > 0.1


def hear(room: Room, pcm: bytes) -> None:
    for i in range(0, len(pcm), PIECE):
        room.feed(pcm[i : i + PIECE])


def test_words_right_at_the_start_are_heard_when_the_room_is_known() -> None:
    """ "Hey Eva, open Chrome": nothing quiet comes first that would show how loud the room is."""
    room = Room()
    hear(room, mixed(2))
    said = mixed(2.5, (0.0, tone(0.8, 6000)))
    taker = TurnTaker(silence=0.8, wait=2, room=room)
    assert [e for e, _ in events(taker, said)] == [Event.STARTED, Event.ENDED]
    # The next turn knows the room from this one.
    again = TurnTaker(silence=0.8, wait=2, room=room)
    assert [e for e, _ in events(again, said)] == [Event.STARTED, Event.ENDED]


def test_words_right_at_the_start_are_heard_in_a_room_never_heard_before() -> None:
    said = mixed(2.5, (0.0, tone(0.8, 6000)))
    taker = TurnTaker(silence=0.8, wait=2, room=Room())
    assert [e for e, _ in events(taker, said)] == [Event.STARTED, Event.ENDED]


def test_a_loud_room_that_is_known_isnt_speech() -> None:
    room = Room()
    hear(room, mixed(3, noise=400))
    taker = TurnTaker(silence=0.8, wait=2, room=room)
    assert [e for e, _ in events(taker, mixed(4, noise=400))] == [Event.NOTHING]
