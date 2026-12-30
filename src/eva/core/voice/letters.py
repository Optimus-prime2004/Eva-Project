"""English words in Tamil letters, the ways the Tamil recogniser writes them.

"chrome" is heard as "க்ரோம்", "excel" as "எக்ஸெல்" or "எக்ஸல்". The spellings are made from how the
word sounds, so they also work for a program nobody thought of. Several are given: which of them
comes closest is for the recogniser to say.
"""

from __future__ import annotations

import re
from functools import lru_cache
from itertools import product

from eva.core.voice.sounds import Look, english_sounds

MOST = 16  # spellings of one word
_PULLI = "\u0bcd"

_CONSONANT = {
    "p": ("ப",), "b": ("ப",), "t": ("ட",), "d": ("ட",), "ɾ": ("ட",), "T": ("ட",), "k": ("க",),
    "ɡ": ("க",), "f": ("ஃப", "ப"), "v": ("வ",), "w": ("வ",), "θ": ("த",), "ð": ("த",),
    "s": ("ஸ", "ச"), "z": ("ஸ",), "ʃ": ("ஷ",), "ʒ": ("ஜ",), "ʤ": ("ஜ",), "ʧ": ("ச",), "m": ("ம",),
    "n": ("ன",), "ŋ": ("ங",), "l": ("ல",), "ɹ": ("ர",), "j": ("ய",), "h": ("ஹ",),
}  # fmt: skip
# A vowel at the start of a word or after another one, and as the sign on a consonant.
_VOWEL: dict[str, tuple[tuple[str, str], ...]] = {
    "æ": (("ஆ", "ா"), ("ஏ", "ே"), ("அ", "")), "ɑ": (("ஆ", "ா"), ("ஓ", "ோ")),
    "ɔ": (("ஓ", "ோ"), ("ஆ", "ா")), "ə": (("அ", ""), ("எ", "ெ")), "ᵊ": (("அ", ""), ("இ", "ி")),
    "ʌ": (("அ", ""),), "ɛ": (("எ", "ெ"), ("அ", "")), "ɪ": (("இ", "ி"),), "ᵻ": (("இ", "ி"),),
    "i": (("ஈ", "ீ"), ("இ", "ி")), "ʊ": (("உ", "ு"),), "u": (("ஊ", "ூ"), ("உ", "ு")),
    "A": (("ஏ", "ே"), ("எ", "ெ")), "I": (("ஐ", "ை"), ("ஆய்", "ாய்")), "O": (("ஓ", "ோ"), ("ஒ", "ொ")),
    "W": (("அவு", "வு"), ("ஔ", "ௌ")), "Y": (("ஆய்", "ாய்"), ("ஓய்", "ோய்")),
    "ɜ": (("எ", "ெ"), ("ஒ", "ொ"), ("அ", "")),
}  # fmt: skip
_SHORT = frozenset("æəɛɪʌᵊʊ")


def _written(sounds: str) -> set[str]:
    """The best spellings of one word's sounds, the likeliest choices first."""
    marks = [c for c in sounds if c in _CONSONANT or c in _VOWEL]
    choices: list[tuple[tuple[int, str], ...]] = []
    after = ""  # what came before, to know where a sign goes and what is doubled
    for i, c in enumerate(marks):
        following = marks[i + 1] if i + 1 < len(marks) else ""
        if c in _VOWEL:
            forms = _VOWEL[c]
            sign = after in _CONSONANT
            choices.append(tuple((n, f[1] if sign else f[0]) for n, f in enumerate(forms)))
        else:
            letters = ("ந",) if c == "n" and not after else _CONSONANT[c]
            end = "" if following in _VOWEL else _PULLI
            found = [(n, letter + end) for n, letter in enumerate(letters)]
            if c in "ptkɾbd" and after in _SHORT and following in _VOWEL:
                found.insert(0, (0, f"{letters[0]}{_PULLI}{letters[0]}"))  # "செட்டிங்"
                found[1] = (1, found[1][1])
            if c == "ŋ" and following:
                found = [(0, "ங்")]
            choices.append(tuple(found))
        after = c
    ranked = sorted(
        (sum(n for n, _ in way), "".join(s for _, s in way))
        for way in product(*(c[:3] if len(choices) < 9 else c[:2] for c in choices[:14]))
    )
    return {text for _, text in ranked[:MOST]}


@lru_cache(maxsize=2048)
def _word(word: str, look: Look) -> tuple[str, ...]:
    parts = [_written(re.sub("[ˈˌ ]", "", part)) for part in english_sounds(word, look).split()]
    ways = [""]
    for found in parts:
        ways = [a + b for a in ways[:4] for b in sorted(found, key=len)][:MOST]
    return tuple(ways)


def in_tamil_letters(word: str, look: Look) -> tuple[str, ...]:
    """How a word may be written in Tamil letters. A Tamil word is written the one way it is."""
    return (word,) if any("\u0b80" <= c <= "\u0bff" for c in word) else _word(word, look)
