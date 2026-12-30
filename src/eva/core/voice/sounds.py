"""Words as the sounds each of Eva's voices was trained on.

The English voice reads a published list of words (Misaki, Apache-2.0); the Tamil voice reads IPA
made from Tamil spelling (tamil.py). Tanglish goes to the Tamil voice: Tamil words typed in English
letters by their spelling, English words by the list with an Indian accent. So one voice reads a
whole sentence, whichever languages are mixed in it.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from eva.core.ai.language import Language, detect, is_tanglish_word
from eva.core.voice.reading import Said, read_out
from eva.core.voice.tamil import word_sounds

type Look = Callable[[str], str | None]  # a word to its sounds in the English list, or None

# Common Tanglish words, in the spelling that says how they sound.
_SCRIPT = dict(
    pair.split("=")
    for pair in """
    enna=என்ன ennoda=என்னோட enoda=என்னோட unga=உங்க ungal=உங்கள் ungaluku=உங்களுக்கு
    ungalukku=உங்களுக்கு enaku=எனக்கு enakku=எனக்கு unaku=உனக்கு unakku=உனக்கு naan=நான் naa=நா
    nee=நீ neenga=நீங்க eppadi=எப்படி epdi=எப்படி eppo=எப்போ enga=எங்க inga=இங்க anga=அங்க
    yaaru=யாரு yen=ஏன் edhu=எது idhu=இது ithu=இது adhu=அது athu=அது indha=இந்த intha=இந்த
    andha=அந்த antha=அந்த ippo=இப்போ ippa=இப்ப apparam=அப்புறம் aprom=அப்புறம் naalaiku=நாளைக்கு
    naalaikku=நாளைக்கு nalaiku=நாளைக்கு nalaikku=நாளைக்கு innaiku=இன்னைக்கு innaikku=இன்னைக்கு
    inniku=இன்னிக்கு netru=நேற்று kaalaila=காலைல kaalai=காலை maalai=மாலை raathiri=ராத்திரி
    mani=மணி maniku=மணிக்கு manikku=மணிக்கு nimisham=நிமிஷம் pannu=பண்ணு panna=பண்ண
    pannunga=பண்ணுங்க pannren=பண்றேன் panren=பண்றேன் pannanum=பண்ணணும் pannitu=பண்ணிட்டு
    panni=பண்ணி pannalaama=பண்ணலாமா panreengala=பண்றீங்களா sollu=சொல்லு sollunga=சொல்லுங்க
    solla=சொல்ல solren=சொல்றேன் kelu=கேளு kelunga=கேளுங்க paaru=பாரு paarunga=பாருங்க
    vaanga=வாங்க vaa=வா vandhu=வந்து poganum=போகணும் poren=போறேன் poi=போய் iruku=இருக்கு
    irukku=இருக்கு irukka=இருக்கா irukkinga=இருக்கீங்க irukeenga=இருக்கீங்க illa=இல்ல
    illai=இல்லை aama=ஆமா seri=சரி sari=சரி romba=ரொம்ப konjam=கொஞ்சம் nalla=நல்ல
    mattum=மட்டும் thaan=தான் venum=வேணும் vendum=வேண்டும் vendam=வேண்டாம் venaam=வேணாம்
    theriyum=தெரியும் theriyala=தெரியல puriyala=புரியல mudiyum=முடியும் mudiyuma=முடியுமா
    mudiyadhu=முடியாது mudiyathu=முடியாது gnabagam=ஞாபகம் nyabagam=ஞாபகம் paduthu=படுத்து
    podu=போடு podunga=போடுங்க kudu=குடு kudunga=குடுங்க eduthu=எடுத்து anuppu=அனுப்பு
    anuppunga=அனுப்புங்க thira=திற thirandhu=திறந்து velai=வேலை saptiya=சாப்டியா
    saapadu=சாப்பாடு thanni=தண்ணி veedu=வீடு amma=அம்மா appa=அப்பா vanakkam=வணக்கம்
    nandri=நன்றி kitta=கிட்ட kooda=கூட rendu=ரெண்டு onnu=ஒண்ணு moonu=மூணு naalu=நாலு
    anju=அஞ்சு aaru=ஆறு ezhu=ஏழு ettu=எட்டு onbadhu=ஒன்பது pathu=பத்து ah=ஆ la=ல le=ல ku=கு
    kku=க்கு nu=ன்னு oda=ஓட um=உம் na=னா eva=ஈவா
    """.split()
)

# Technical words that no list has, written with words it has or as letters.
_TECHNICAL = {
    "json": "jason", "sql": "sequel", "mysql": "my sequel", "sqlite": "sequel light",
    "async": "ay sink", "regex": "rej ex", "github": "git hub", "javascript": "java script",
    "typescript": "type script", "localhost": "local host", "numpy": "num pie", "npm": "N P M",
    "url": "U R L", "urls": "U R Ls", "api": "A P I", "apis": "A P Is", "html": "H T M L",
    "css": "C S S", "http": "H T T P", "https": "H T T P S", "pdf": "P D F", "usb": "U S B",
    "cpu": "C P U", "gpu": "G P U", "ui": "U I", "ai": "A I", "pc": "P C", "id": "I D",
    "wifi": "why fie", "whatsapp": "watts app", "spotify": "spot if I",
    "chatgpt": "chat G P T", "ollama": "oh llama",
    "vscode": "V S code", "vs": "V S", "backend": "back end", "frontend": "front end",
    "kubernetes": "koober netties", "nginx": "engine X", "eva": "eeva", "am": "am",
}  # fmt: skip
_LETTERS = dict(
    zip(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        "ˈA bˈi sˈi dˈi ˈi ˈɛf ʤˈi ˈAʧ ˈI ʤˈA kˈA ˈɛl ˈɛm ˈɛn ˈO pˈi kjˈu ˈɑɹ ˈɛs tˈi jˈu vˈi "
        "dˈʌbəljˌu ˈɛks wˈI zˈi".split(),
        strict=True,
    )
)
_WEAK = {"the": "ðə", "a": "ə", "an": "ən", "to": "tə", "and": "ænd", "of": "ʌv", "eva": "ˈivə"}

# Tamil in English letters. The longest match counts; "|" before a consonant marks a soft one.
_LATIN = (
    ("nth", "nt"), ("ndh", "nd"), ("nj", "ndʒ"), ("ng", "ŋɡ"), ("nd", "ɳɖ"), ("tth", "tt"),
    ("thth", "tt"), ("th", "t"), ("dh", "d"), ("zh", "ɻ"), ("sh", "ʂ"), ("cch", "ttʃ"),
    ("ch", "tʃ"), ("ph", "f"), ("kh", "k"), ("gh", "ɡ"), ("bh", "b"), ("aai", "aːj"),
    ("aa", "aː"), ("ee", "iː"), ("oo", "uː"), ("ii", "iː"), ("uu", "uː"), ("ae", "eː"),
    ("ai", "aɪ"), ("au", "aʊ"), ("ea", "iː"), ("oa", "oː"), ("a", "ʌ"), ("i", "i"), ("u", "u"),
    ("e", "e"), ("o", "o"), ("b", "b"), ("c", "k"), ("d", "ɖ"), ("f", "f"), ("g", "ɡ"),
    ("h", "h"), ("j", "dʒ"), ("k", "k"), ("l", "l"), ("m", "m"), ("n", "n"), ("p", "p"),
    ("q", "k"), ("r", "ɾ"), ("s", "s"), ("t", "ʈ"), ("v", "v"), ("w", "v"), ("x", "ks"),
    ("y", "j"), ("z", "z"),
)  # fmt: skip
# The sounds of the English list as a Tamil speaker says them.
_INDIAN = {
    "A": "eː", "I": "aɪ", "O": "oː", "W": "aʊ", "Y": "oːj", "æ": "eː", "ɑ": "aː", "ɔ": "oː",
    "ə": "ʌ", "ɛ": "e", "ɜ": "ʌ", "ɪ": "i", "ɹ": "ɾ", "ʃ": "ʂ", "ʊ": "u", "ʒ": "dʒ", "ʔ": "ʈ",
    "ʤ": "dʒ", "ʧ": "tʃ", "θ": "t", "ð": "d", "t": "ʈ", "d": "ɖ", "w": "v", "ᵊ": "ʌ", "ᵻ": "i",
    "i": "iː", "u": "uː", "ˌ": "",
}  # fmt: skip
# And Tamil sounds as the English voice says them, for names.
_ENGLISH = (
    ("aɪ", "I"), ("aʊ", "W"), ("aː", "ɑ"), ("iː", "i"), ("uː", "u"), ("eː", "A"), ("oː", "O"),
    ("tʃ", "ʧ"), ("dʒ", "ʤ"), ("ʈ", "t"), ("ɖ", "d"), ("ɳ", "n"), ("ɲ", "n"), ("ɭ", "l"),
    ("ɻ", "ɹ"), ("ɾ", "ɹ"), ("r", "ɹ"), ("ʂ", "ʃ"), ("e", "ɛ"), ("o", "O"),
)  # fmt: skip


# Tamil first: its vowel signs are not letters, so the other rule would cut words at them.
_WORDS = re.compile(r"[\u0b80-\u0bff]+|[^\W\d_]+(?:'[^\W\d_]+)?|,")


@dataclass(frozen=True)
class Spoken:
    """What a voice is given, and how much of it belongs to each piece of the text."""

    sounds: str
    parts: tuple[tuple[Said, int], ...]


def latin_sounds(word: str) -> str:
    word = re.sub(r"[^a-z]", "", word.casefold())
    out, i = "", 0
    while i < len(word):
        for letters, said in _LATIN:
            if word.startswith(letters, i):
                out, i = out + said, i + len(letters)
                break
    first = re.search(r"aː|aɪ|aʊ|iː|uː|eː|oː|[ʌiueo]", out)
    return f"{out[: first.start()]}ˈ{out[first.start() :]}" if first else out


def _as_english(tamil: str) -> str:
    for a, b in _ENGLISH:
        tamil = tamil.replace(a, b)
    return tamil


def _listed(word: str, look: Look) -> str | None:
    """An English word by the list: also as letters, as a technical word, or as two words."""
    small = word.casefold()
    if small in _WEAK:
        return _WEAK[small]
    if small in _TECHNICAL:
        return " ".join(
            "".join(_LETTERS.get(c, "z") for c in w) if w.rstrip("s").isupper() and w != "I"
            else _WEAK.get(w) or look(w) or _as_english(latin_sounds(w))
            for w in _TECHNICAL[small].split()
        )  # fmt: skip
    if found := look(small):
        return found
    if word.isupper() and len(word) <= 5:
        return " ".join(_LETTERS.get(c, "") for c in word)
    parts = re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", word)
    if len(parts) > 1 and "'" not in word:
        return " ".join(_listed(p, look) or _as_english(latin_sounds(p)) for p in parts)
    for ending, said in (("'s", "z"), ("s", "z"), ("ed", "d"), ("ing", "ɪŋ")):
        if small.endswith(ending) and (stem := look(small.removesuffix(ending))):
            return stem + said
    return None


def _english_word(word: str, look: Look) -> str:
    if "\u0b80" <= word[0] <= "\u0bff":
        return _as_english(word_sounds(word))
    return _listed(word, look) or _as_english(latin_sounds(word))


def english_sounds(word: str, look: Look) -> str:
    """How an English word sounds, in the letters of the English list."""
    return _listed(word, look) or _as_english(latin_sounds(word))


def _tamil_word(word: str, look: Look) -> str:
    if "\u0b80" <= word[0] <= "\u0bff":
        return word_sounds(word)
    small = word.casefold()
    if small in _SCRIPT:
        return word_sounds(_SCRIPT[small])
    if is_tanglish_word(small) or (found := _listed(word, look)) is None:
        return latin_sounds(word)
    return "".join(_INDIAN.get(c, c) for c in found.replace("ɜɹ", "ʌɾ"))


def is_tamil(text: str) -> bool:
    return detect(text) in (Language.TAMIL, Language.TANGLISH)


def spoken(text: str, look: Look, *, tamil: bool) -> Spoken:
    """One sentence for the Tamil voice, or for the English one."""
    word_of = _tamil_word if tamil else _english_word
    out: list[str] = []
    parts: list[tuple[Said, int]] = []
    for said in read_out(text, tamil=tamil):
        words = _WORDS.findall(said.words)
        made = ""
        for word in words:
            made = made + "," if word == "," else f"{made} {word_of(word, look)}"
        made = made.strip() + said.pause
        if not made:
            continue
        if out and not said.joined:
            made = " " + made
        out.append(made)
        parts.append((said, len(made)))
    line = "".join(out)
    return Spoken(line if line[-1:] in (".", "!", "?") or not line else f"{line}.", tuple(parts))
