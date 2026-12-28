"""How Tamil is pronounced, as the sounds the Tamil voice was trained on (IPA).

Tamil spelling says nearly everything: a stop is hard at the start of a word and when doubled, and
soft after a nasal and between vowels. Written for Eva from the published description of Tamil
phonology; no other program's rules or data are used.
"""

from __future__ import annotations

import re

_VOWELS = {
    "அ": "ʌ", "ஆ": "aː", "இ": "i", "ஈ": "iː", "உ": "u", "ஊ": "uː", "எ": "e", "ஏ": "eː",
    "ஐ": "aɪ", "ஒ": "o", "ஓ": "oː", "ஔ": "aʊ",
}  # fmt: skip
_SIGNS = {
    "ா": "aː", "ி": "i", "ீ": "iː", "ு": "u", "ூ": "uː", "ெ": "e", "ே": "eː", "ை": "aɪ",
    "ொ": "o", "ோ": "oː", "ௌ": "aʊ",
}  # fmt: skip
_PLAIN = {
    "ங": "ŋ", "ஞ": "ɲ", "ண": "ɳ", "ந": "n", "ம": "m", "ன": "n", "ய": "j", "ர": "ɾ", "ல": "l",
    "வ": "v", "ழ": "ɻ", "ள": "ɭ", "ற": "r", "ஜ": "dʒ", "ஷ": "ʂ", "ஸ": "s", "ஹ": "h",
}  # fmt: skip
# hard (first or doubled), soft (between vowels), after a nasal
_STOPS = {
    "க": ("k", "ɡ", "ɡ"), "ச": ("tʃ", "s", "dʒ"), "ட": ("ʈ", "ɖ", "ɖ"), "த": ("t", "d", "d"),
    "ப": ("p", "b", "b"),
}  # fmt: skip
_NASALS = frozenset("ஙஞணநமன")
_PULLI = "்"
_WORD = re.compile(r"[\u0b80-\u0bff]+")


def _letters(word: str) -> list[tuple[str, str | None]]:
    """(letter, its vowel sound): "" after a pulli, None for a vowel that stands alone."""
    found: list[tuple[str, str | None]] = []
    i = 0
    while i < len(word):
        char = word[i]
        after = word[i + 1 : i + 2]
        if char in _VOWELS:
            found.append((char, None))
        elif char in _PLAIN or char in _STOPS:
            if after == _PULLI:
                found.append((char, ""))
                i += 1
            elif after in _SIGNS:
                found.append((char, _SIGNS[after]))
                i += 1
            else:
                found.append((char, "ʌ"))
        elif char == "ஃ" and after in ("ப", "ஜ"):  # used to write f and z
            found.append(("f" if after == "ப" else "z", _SIGNS.get(word[i + 2 : i + 3], "ʌ")))
            if word[i + 2 : i + 3] == _PULLI:
                found[-1] = (found[-1][0], "")
            i += 1 + (word[i + 2 : i + 3] in _SIGNS or word[i + 2 : i + 3] == _PULLI)
        i += 1
    return found


def word_sounds(word: str) -> str:
    letters = _letters(word.replace("க்ஷ", "க்ஷ").replace("ஸ்ரீ", "ஸ்ரீ"))
    out: list[str] = []
    for i, (letter, vowel) in enumerate(letters):
        before = letters[i - 1] if i else None
        doubled = before is not None and before == (letter, "")
        if vowel is None:
            out.append(_VOWELS[letter])
            continue
        if letter in _STOPS:
            hard, soft, nasal = _STOPS[letter]
            joined = before is not None and before[1] == ""
            if i == 0:
                sound = "s" if letter == "ச" else hard
            elif doubled or vowel == "" or (joined and before and before[0] in _STOPS):
                sound = hard
            elif joined and before and before[0] in _NASALS:
                sound = nasal
            elif joined and before and before[0] == "ற":
                sound = hard
            else:
                sound = soft
            if vowel == "" and i + 1 < len(letters) and letters[i + 1][0] == letter == "ச":
                sound = "t"  # the first half of a doubled "ch"
        elif letter == "ற":
            sound = (
                "t" if vowel == "" and i + 1 < len(letters) and letters[i + 1][0] == "ற" else "r"
            )
            if doubled:
                sound = "r"
            elif before is not None and before == ("ன", ""):
                sound = "dr"
        else:
            sound = _PLAIN.get(letter, letter)
        out.append(sound + vowel)
    if not out:
        return ""
    joined_up = "".join(out)
    first = re.search(r"aː|aɪ|aʊ|iː|uː|eː|oː|[ʌiueo]", joined_up)
    at = first.start() if first else 0
    return joined_up[:at] + "ˈ" + joined_up[at:]


def sounds(text: str) -> str:
    """``text`` as sounds, one line for each sentence. What isn't Tamil script stays as it is."""
    lines = re.split(r"(?<=[.!?।])\s+|\n+", text)
    return "\n".join(_WORD.sub(lambda m: word_sounds(m.group()), line) for line in lines if line)
