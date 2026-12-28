"""Which language somebody is writing: English, Tamil, or Tanglish (Tamil in English letters)."""

from __future__ import annotations

import re
import unicodedata
from enum import StrEnum


class Language(StrEnum):
    ENGLISH = "english"
    TAMIL = "tamil"
    TANGLISH = "tanglish"


_WORD = re.compile(r"[a-z]+")
# Common Tamil words as people type them. None of them is also an everyday English word; the few
# that are ("en", "nee", "pa") are left out, because one of them would turn English into Tanglish.
_TANGLISH = frozenset(
    """
    enna ennada epdi eppadi eppo eppothu enga yaaru yaru yen edhu ethu evlo evvalavu ethana
    ethanai naan naa unga ungal unaku unakku enaku enakku ennoda enoda unnoda namma avan aval
    avanga idhu ithu adhu athu indha intha andha antha inga anga ippo ippa apparam aprom pinnadi
    munnadi naalaiku naalaikku nalaiku nalaikku naalai naalaki innaiku innaikku inniku innikku
    netru nethu kaalaila kaalaiyila kaalai maalai maalaila saayangalam saayandharam raathiri
    rathiri madhiyam mathiyam mani maniku manikku manikki nimisham nimishathula pannu panna
    pannunga pannren panren pannanum pannitu panni pannuda pannuva pannalaama sollu sollunga solla
    solren solren sollungal kelu kelunga paaru parunga paarunga paarkanum vaanga vaa vandhu vanthu
    poganum poren poi po iruku irukku irukka irukaa irukkinga irukeenga irundha illa illai illaya
    aama aamaam seri sari romba konjam nalla nallaa mattum thaan dhaan venum vendum vendam venaam
    theriyum theriyala theriyuma puriyala puriyudhu puriyuthu mudiyuma mudiyum mudiyathu mudiyadhu
    gnabagam nyabagam njabagam nyabagapaduthu paduthu paduthunga podu podunga kudu kudunga eduthu
    anuppu anupu anuppunga thirandhu thira velai velaiya vela saptiya saapteengala saapadu thanni
    veedu veetuku amma appa anna akka thambi kitta kooda vanakkam nandri nanri da di dei machan
    macha
    """.split()
)
_WEAK = frozenset({"da", "di", "po", "amma", "appa", "anna", "kooda", "mani", "macha", "machan"})


def is_tanglish_word(word: str) -> bool:
    return word in _TANGLISH


def detect(text: str) -> Language | None:
    """None when there is nothing to go by, like numbers or a single name."""
    letters = [c for c in text if c.isalpha() or unicodedata.category(c).startswith("M")]
    if not letters:
        return None
    tamil = sum("\u0b80" <= c <= "\u0bff" for c in letters)
    if tamil * 4 >= len(letters):
        return Language.TAMIL
    words = _WORD.findall(text.casefold())
    if not words:
        return None
    hits = [w for w in words if w in _TANGLISH]
    strong = [w for w in hits if w not in _WEAK]
    if len(strong) >= 2 or (strong and len(words) <= 8) or len(hits) * 2 >= len(words) >= 3:
        return Language.TANGLISH
    return Language.ENGLISH
