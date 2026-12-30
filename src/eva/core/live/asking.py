""" "What's the weather in Chennai?": which service a question is for, and the words it would get."""

from __future__ import annotations

import re
from dataclasses import dataclass

from eva.core.ai.intents import plain_request
from eva.core.policy.web import typed_address


@dataclass(frozen=True)
class Look:
    kind: str  # weather, money, news, article or page
    words: str = ""  # a place, "USD INR", a subject or an address
    amount: str = "1"
    briefing: bool = False  # it goes into the daily briefing


_IN = r"(?:in|at|for|of)"
_LA = r"\s*(?:la|le|ல|லே|இல்|யில்)"
_PLACE = r"(?P<words>[^\W\d_][^\d?!,;:]{1,59}?)"
_WHEN = r"(?:\s+(?:today|now|right now|tomorrow|this week|innaiku|ippo|naalaiku|இன்னைக்கு|இன்று|இப்போ|நாளைக்கு))?"
_WEATHER = r"(?:weather|temperature|forecast|climate|வானிலை|வெதர்|வெப்பநிலை)"
_HOW = r"(?:\s+(?:eppadi|epdi|enna|evlo|evvalavu|எப்படி|என்ன|எவ்வளவு|எவ்ளோ)(?:\s+(?:irukk?u|iruku|இருக்கு|இருக்கும்))?)?"
_WEATHER_FORMS = (
    rf"(?:(?:what(?:'s|\s+is)|how(?:'s|\s+is)|show(?:\s+me)?|tell\s+me|check|get)\s+)?(?:the\s+)?(?:current\s+)?{_WEATHER}(?:\s+like)?{_WHEN}(?:\s+{_IN}\s+{_PLACE})?{_WHEN}",
    rf"(?:will|is)\s+it\s+(?:going\s+to\s+)?(?:rain|raining)(?:\s+{_IN}\s+{_PLACE})?{_WHEN}",
    rf"(?:(?:innaiku|naalaiku|இன்னைக்கு|நாளைக்கு|இன்று|நாளை)\s+)?{_PLACE}{_LA}\s+(?:(?:innaiku|naalaiku|இன்னைக்கு|நாளைக்கு|இன்று|நாளை)\s+)?{_WEATHER}{_HOW}",
    rf"(?:innaiku|naalaiku|இன்னைக்கு|நாளைக்கு|இன்று|நாளை)\s+(?:{_WEATHER}{_HOW}|(?:mazhai|மழை)\s+(?:varuma|peiyuma|வருமா|பெய்யுமா))",
    rf"{_WEATHER}{_HOW}",
)  # fmt: skip
_NEWS_FORMS = (
    r"(?:(?:what(?:'s|\s+is|\s+are)|show(?:\s+me)?|tell\s+me|read(?:\s+me)?|give\s+me|any)\s+)?(?:the\s+)?"
    r"(?:(?:latest|today'?s?|current|top|recent)\s+)*(?:news|headlines)(?:\s+(?:today|now))?",
    r"what(?:'s|\s+is)\s+happening\s+in\s+the\s+world(?:\s+today)?",
    r"(?:innaiku|இன்னைக்கு|இன்று|இன்றைய|inraiya)\s+(?:enna\s+|என்ன\s+)?(?:news|seithi|செய்திகள்|செய்தி|நியூஸ்)(?:\s+\S+)?",
)
_CODES = {
    "USD": "usd|us dollars?|dollars?|டாலர்|டாலர்கள்", "INR": "inr|rupees?|rs|indian rupees?|ரூபாய்|ரூபா|rubai|roobai",
    "EUR": "eur|euros?", "GBP": "gbp|pounds?|british pounds?", "MYR": "myr|ringgits?|malaysian ringgits?",
    "SGD": "sgd|singapore dollars?", "AED": "aed|dirhams?", "AUD": "aud|australian dollars?",
    "CAD": "cad|canadian dollars?", "JPY": "jpy|yen", "CNY": "cny|yuan", "CHF": "chf|swiss francs?",
}  # fmt: skip


def _code(name: str) -> str | None:
    return next((c for c, names in _CODES.items() if re.fullmatch(names, name, re.I)), None)


_MONEY = r"[^\W\d_]+(?:\s[^\W\d_]+)?"
_MONEY_FORMS = (
    rf"(?:(?:convert|change|what(?:'s|\s+is)|how\s+much\s+is)\s+)?(?P<amount>\d[\d,]*(?:\.\d+)?)\s*(?P<a>{_MONEY})\s+(?:in|to|into|worth\s+in)\s+(?P<b>{_MONEY})",
    rf"(?:what(?:'s|\s+is)\s+)?(?:the\s+)?(?:exchange\s+rate|rate)\s+(?:of|for|from)\s+(?P<a>{_MONEY})\s+(?:to|in|and)\s+(?P<b>{_MONEY})",
    rf"(?P<a>{_MONEY})\s+to\s+(?P<b>{_MONEY})(?:\s+(?:exchange\s+)?rate)?",
    rf"(?P<amount>\d[\d,]*(?:\.\d+)?)\s*(?P<a>{_MONEY})\s+(?:evlo|evvalavu|எவ்வளவு|எவ்ளோ)\s+(?P<b>{_MONEY})",
)  # fmt: skip
_ARTICLE_FORMS = (
    r"(?:look\s+up|search|check)\s+(?P<words>.{2,80}?)\s+(?:on|in)\s+wikipedia",
    r"(?:what\s+does\s+)?wikipedia\s+(?:say\s+about|on|about|for)\s+(?P<words>.{2,80})",
    r"(?P<words>.{2,80}?)\s+(?:pathi|patri|பற்றி|பத்தி)\s+wikipedia\s*(?:la|ல)?\s+\S+(?:\s+\S+)?",
)
_PAGE_FORMS = (
    r"(?:summari[sz]e|read|explain|give\s+me\s+a\s+summary\s+of)\s+(?:this\s+|the\s+)?(?:page|website|site|article|link)?\s*:?\s*(?P<words>https?://[^\s]+)",
    # "Explain socket.io" is a question about a library.
    r"(?:(?:summari[sz]e|read)\s+|(?:explain|give\s+me\s+a\s+summary\s+of)\s+(?=\S*/|(?:this\s+|the\s+)?(?:page|website|site|article|link)\b))(?:this\s+|the\s+)?(?:page|website|site|article|link)?\s*:?\s*(?P<words>[^\s]+\.[^\s]+)",
    r"(?P<words>https?://[^\s]+)\s+(?:summari[sz]e|summary|padi|padichu\s+\S+|சுருக்கமா\S*|சுருக்கம்)\s*\S*",
)


def _read(text: str, forms: tuple[str, ...]) -> dict[str, str] | None:
    for form in forms:
        if (found := re.fullmatch(form, text, re.I)) is not None:
            return {k: v.strip() for k, v in found.groupdict().items() if v}
    return None


def asking(text: str) -> Look | None:
    """None: it asks for nothing that has to be looked up."""
    asked = plain_request(text).strip().rstrip("?!. ")
    if (found := _read(asked, _WEATHER_FORMS)) is not None:
        return Look("weather", found.get("words", ""))
    if _read(asked, _NEWS_FORMS) is not None:
        return Look("news")
    if (found := _read(asked, _MONEY_FORMS)) is not None:
        a, b = (_code(found[k]) for k in ("a", "b"))
        if a and b and a != b:
            return Look("money", f"{a} {b}", found.get("amount", "1").replace(",", ""))
    if (found := _read(asked, _ARTICLE_FORMS)) is not None:
        return Look("article", found["words"])
    if (found := _read(asked, _PAGE_FORMS)) is not None and typed_address(found["words"]):
        return Look("page", found["words"])
    return None
