"""From written text to words as a person reads them: numbers, times, dates, amounts, units and
names of technical things, in English and in Tamil. Each piece keeps its place in the text, so
captions can follow."""

from __future__ import annotations

import re
from dataclasses import dataclass

# -- numbers ---------------------------------------------------------------------------------------

_ONES = """zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen
fifteen sixteen seventeen eighteen nineteen""".split()
_TENS = "x x twenty thirty forty fifty sixty seventy eighty ninety".split()
_ODD_ORDINALS = {
    "one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth",
    "nine": "ninth", "twelve": "twelfth",
}  # fmt: skip
_BIG = ((10**12, "trillion"), (10**9, "billion"), (10**6, "million"), (1000, "thousand"))
MONTHS = """January February March April May June July August September October November
December""".split()
_TA_MONTHS = """ஜனவரி பிப்ரவரி மார்ச் ஏப்ரல் மே ஜூன் ஜூலை ஆகஸ்ட் செப்டம்பர் அக்டோபர் நவம்பர்
டிசம்பர்""".split()

_TA_ONES = """பூஜ்ஜியம் ஒன்று இரண்டு மூன்று நான்கு ஐந்து ஆறு ஏழு எட்டு ஒன்பது பத்து பதினொன்று
பன்னிரண்டு பதின்மூன்று பதினான்கு பதினைந்து பதினாறு பதினேழு பதினெட்டு பத்தொன்பது""".split()
_TA_TENS = "x x இருபது முப்பது நாற்பது ஐம்பது அறுபது எழுபது எண்பது தொண்ணூறு".split()
_TA_TENS_AND = "x x இருபத்தி முப்பத்தி நாற்பத்தி ஐம்பத்தி அறுபத்தி எழுபத்தி எண்பத்தி தொண்ணூற்றி".split()
_TA_HUNDREDS = "x நூறு இருநூறு முன்னூறு நானூறு ஐநூறு அறுநூறு எழுநூறு எண்ணூறு தொள்ளாயிரம்".split()


def english_number(value: int) -> str:
    if value < 20:
        return _ONES[value]
    if value < 100:
        return _TENS[value // 10] + (f" {_ONES[value % 10]}" if value % 10 else "")
    if value < 1000:
        rest = f" and {english_number(value % 100)}" if value % 100 else ""
        return f"{_ONES[value // 100]} hundred{rest}"
    for size, name in _BIG:
        if value >= size:
            left = value % size
            joined = f" {'and ' if left < 100 else ''}{english_number(left)}" if left else ""
            return f"{english_number(value // size)} {name}{joined}"
    raise AssertionError


def ordinal(value: int) -> str:
    *before, last = english_number(value).split(" ")
    if last in _ODD_ORDINALS:
        last = _ODD_ORDINALS[last]
    else:
        last = last[:-1] + "ieth" if last.endswith("y") else last + "th"
    return " ".join([*before, last])


def english_year(value: int) -> str:
    if value % 1000 < 10 or not 1100 <= value < 2100:
        return english_number(value)
    first, last = divmod(value, 100)
    if last == 0:
        return f"{english_number(first)} hundred"
    return f"{english_number(first)} {'oh ' if last < 10 else ''}{english_number(last)}"


def tamil_number(value: int) -> str:
    if value < 20:
        return _TA_ONES[value]
    if value < 100:
        tens, ones = divmod(value, 10)
        return f"{_TA_TENS_AND[tens]} {_TA_ONES[ones]}" if ones else _TA_TENS[tens]
    if value < 1000:
        hundreds, rest = divmod(value, 100)
        if not rest:
            return _TA_HUNDREDS[hundreds]
        joined = _TA_HUNDREDS[hundreds].replace("நூறு", "நூற்றி").replace("ஆயிரம்", "ஆயிரத்து")
        joined = joined.replace("தொள்ளாயிரம்", "தொள்ளாயிரத்து")
        return f"{joined} {tamil_number(rest)}"
    if value < 100_000:
        many, rest = divmod(value, 1000)
        # the last vowel melts into "ஆயிரம்": இரண்டு + ஆயிரம் is இரண்டாயிரம்
        start = "ஆ" if many == 1 else "ஐயா" if many == 5 else tamil_number(many)[:-1] + "ா"
        return f"{start}யிரத்து {tamil_number(rest)}" if rest else f"{start}யிரம்"
    for size, whole, joined in ((10**7, "கோடி", "கோடியே"), (10**5, "லட்சம்", "லட்சத்து")):
        if value >= size:
            many, rest = divmod(value, size)
            start = "ஒரு" if many == 1 else tamil_number(many)
            return f"{start} {joined} {tamil_number(rest)}" if rest else f"{start} {whole}"
    raise AssertionError


# -- what is written ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Said:
    """A piece of the text and how it is read: words, with spaces. ``pause``: what follows it."""

    start: int
    length: int
    words: str
    pause: str = ""  # "," "." "?" "!"
    joined: bool = False  # belongs to the word before it: the "ah" of "code-ah"


_MONTH = "|".join(m[:3] + (f"(?:{m[3:]})?" if m[3:] else "") for m in MONTHS)
_TOKEN = re.compile(
    rf"""(?ix)
    (?P<iso>\b(?P<y>\d{{4}})-(?P<m>\d\d)-(?P<d>\d\d)\b)
    |(?P<dmy>\b(?P<d2>\d\d?)[/.-](?P<m2>\d\d?)[/.-](?P<y2>\d{{4}})\b)
    |(?P<named>\b(?:(?P<d3>\d\d?)(?:st|nd|rd|th)?\s+(?P<mon>{_MONTH})
        |(?P<mon2>{_MONTH})\s+(?P<d4>\d\d?)(?:st|nd|rd|th)?)(?:,?\s+(?P<y3>\d{{4}}))?\b)
    |(?P<time>\b(?P<h>[01]?\d|2[0-3]):(?P<min>[0-5]\d)(?::[0-5]\d)?(?:\s*(?P<ap>[ap])\.?m\b\.?)?)
    |(?P<clock>\b(?P<h2>1[0-2]|0?[1-9])\s*(?P<ap2>[ap])\.?m\b\.?)
    |(?P<money>(?:(?P<sign>[₹$€£])|\bRs\.?|\bINR)\s?(?P<sum>\d[\d,]*(?:\.\d+)?)\b)
    |(?P<ordinal>\b(?P<o>\d{{1,4}})(?:st|nd|rd|th)\b)
    |(?P<number>(?<![\w.])-?\d[\d,]*(?:\.\d+)?
        (?:\s?(?P<unit>%|°C|GB|MB|KB|TB|km|kg|cm|mm|ms|GHz|MHz|Hz|fps|ml)(?!\w))?)
    |(?P<digits>\d)
    |(?P<tamil>[\u0b80-\u0bff]+)
    |(?P<word>[^\W\d_]+(?:['’][^\W\d_]+)?)
    |(?P<sign2>[&+=@/])
    |(?P<stop>[.!?।]+|[,;:…]|\s[–—-]\s|\n)
    """
)
_UNITS = {
    "%": ("percent", "சதவீதம்"), "°c": ("degrees celsius", "டிகிரி"),
    "gb": ("gigabytes", "ஜிபி"), "mb": ("megabytes", "எம்பி"), "kb": ("kilobytes", "கேபி"),
    "tb": ("terabytes", "டிபி"), "km": ("kilometers", "கிலோமீட்டர்"), "kg": ("kilograms", "கிலோ"),
    "cm": ("centimeters", "சென்டிமீட்டர்"), "mm": ("millimeters", "மில்லிமீட்டர்"),
    "ms": ("milliseconds", "மில்லி செகண்ட்"), "ghz": ("gigahertz", "கிகாஹெர்ட்ஸ்"),
    "mhz": ("megahertz", "மெகாஹெர்ட்ஸ்"), "hz": ("hertz", "ஹெர்ட்ஸ்"),
    "fps": ("frames per second", "ஃப்ரேம்ஸ்"), "ml": ("milliliters", "மில்லி"),
}  # fmt: skip
_MONEY = {"$": ("dollars", "டாலர்"), "€": ("euros", "யூரோ"), "£": ("pounds", "பவுண்டு")}
_SIGNS = {"&": ("and", "மற்றும்"), "+": ("plus", "பிளஸ்"), "=": ("equals", "ஈக்குவல்"),
          "@": ("at", "அட்"), "/": ("", "")}  # fmt: skip
_PART_OF_DAY = re.compile(
    r"(?:காலை|மாலை|இரவு|மதியம்|kaalai|maalai|night|morning|evening)\S*\s*$", re.I
)


def _plain(number: str, tamil: bool) -> str:
    say = tamil_number if tamil else english_number
    minus, number = number.startswith("-"), number.lstrip("-").replace(",", "")
    whole, _, part = number.partition(".")
    # a longer one is an identifier, not an amount
    said = " ".join(say(int(c)) for c in whole) if len(whole) > 9 else say(int(whole))
    if part:
        said += (" புள்ளி " if tamil else " point ") + " ".join(say(int(c)) for c in part)
    return (("மைனஸ் " if tamil else "minus ") if minus else "") + said


def _date(day: int, month: int, year: int | None, tamil: bool) -> str | None:
    if not (1 <= day <= 31 and 1 <= month <= 12):
        return None
    if tamil:
        said = f"{_TA_MONTHS[month - 1]} {tamil_number(day)}"
        return f"{said}, {tamil_number(year)}" if year else said
    said = f"{MONTHS[month - 1]} {ordinal(day)}"
    return f"{said}, {english_year(year)}" if year else said


def _time(hour: int, minute: int, half: str, before: str, tamil: bool) -> str:
    if tamil:
        half = half.lower() or ("p" if hour > 12 else "")
        late = hour % 12 + (12 if half == "p" else 0)
        hour = hour % 12 or 12
        said = tamil_number(hour) + (f" {tamil_number(minute)}" if minute else "")
        if not half or _PART_OF_DAY.search(before):
            return said
        if half == "a":
            return f"காலை {said}"
        return f"{'மதியம்' if late < 16 else 'மாலை' if late < 19 else 'இரவு'} {said}"
    said = english_number(hour)
    if minute:
        said += f" {'oh ' if minute < 10 else ''}{english_number(minute)}"
    elif not half:
        said += " hundred" if hour > 12 else " o'clock"
    return f"{said} {half.upper()}M" if half else said


def _month(name: str) -> int:
    return next(i for i, m in enumerate(MONTHS, 1) if m[:3].casefold() == name[:3].casefold())


def _read(found: re.Match[str], text: str, tamil: bool) -> str:
    g = found.groupdict()
    pick = 1 if tamil else 0
    if g["iso"] or g["dmy"]:
        parts = (g["d"], g["m"], g["y"]) if g["iso"] else (g["d2"], g["m2"], g["y2"])
        date = _date(int(parts[0]), int(parts[1]), int(parts[2]), tamil)
        return date or " ".join(_plain(p, tamil) for p in parts)
    if g["named"]:
        day = int(g["d3"] or g["d4"])
        year = int(g["y3"]) if g["y3"] else None
        return _date(day, _month(g["mon"] or g["mon2"]), year, tamil) or found.group()
    if g["time"] or g["clock"]:
        hour, minute = int(g["h"] or g["h2"]), int(g["min"] or 0)
        return _time(hour, minute, g["ap"] or g["ap2"] or "", text[: found.start()], tamil)
    if g["money"]:
        name = _MONEY.get(g["sign"] or "", ("rupees", "ரூபாய்"))[pick]
        if not tamil and g["sum"] == "1":
            name = name[:-1]
        return f"{_plain(g['sum'], tamil)} {name}"
    if g["ordinal"]:
        value = int(g["o"])
        return f"{tamil_number(value)}ஆவது" if tamil else ordinal(value)
    if g["number"]:
        raw = re.sub(r"[^\d.,-]", "", g["number"]).rstrip(",.")
        unit = g["unit"]
        if not unit and not tamil and re.fullmatch(r"(?:19|20)\d\d", raw):
            return english_year(int(raw))
        said = _plain(raw, tamil)
        if unit:
            name = _UNITS[unit.casefold()][pick]
            if not tamil and raw == "1":
                name = name.removesuffix("s")
            said += f" {name}"
        return said
    if g["digits"]:
        return _plain(g["digits"], tamil)
    if g["sign2"]:
        return _SIGNS[g["sign2"]][pick]
    return found.group().replace("’", "'")


def read_out(text: str, *, tamil: bool) -> list[Said]:
    """``tamil``: the sentence is in Tamil or Tanglish, so its numbers are read in Tamil."""
    out: list[Said] = []
    end = 0
    for found in _TOKEN.finditer(text):
        if found["stop"] is not None:
            mark = found.group().strip()[:1]
            if out and not out[-1].pause:
                last = out[-1]
                pause = mark if mark in (".", "!", "?") else "." if mark in ("।", "") else ","
                out[-1] = Said(last.start, last.length, last.words, pause, last.joined)
        elif words := _read(found, text, tamil):
            between = text[end : found.start()]
            joined = bool(out) and not out[-1].pause and between in ("", "-")
            out.append(Said(found.start(), len(found.group()), words, joined=joined))
        end = found.end()
    return out
