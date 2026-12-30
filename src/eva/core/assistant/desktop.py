"""Requests to control this PC or to open a web page, in English, Tamil and Tanglish.

These are rules, so nothing here is guessed by a model. A sentence that isn't clearly one of them is
left to the rest of the conversation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from eva.core.ai.intents import plain_request
from eva.core.policy.web import ADDRESS, SITES, typed_address


@dataclass(frozen=True)
class Level:
    what: str  # volume or brightness
    to: int | None = None
    by: int = 0


@dataclass(frozen=True)
class Mute:
    on: bool


@dataclass(frozen=True)
class Press:
    key: str


@dataclass(frozen=True)
class Window:
    what: str  # minimise, restore, switch or close
    name: str


@dataclass(frozen=True)
class MinimiseAll:
    pass


@dataclass(frozen=True)
class SettingsPage:
    page: str


@dataclass(frozen=True)
class Page:
    site: str
    words: str = ""
    browser: str = ""  # as it was named, or "" for the usual one


type Desktop = Level | Mute | Press | Window | MinimiseAll | SettingsPage | Page

_DO = r"(?:pann[ui]\w*|pannunga|seiy?\w*|vai\w*|vei|podu|பண்ணு\w*|பண்ணுங்க|செய்\w*|வை|போடு)"
_VOLUME = r"(?:volume|sound|audio|வால்யூம்|வால்யும்|வாலியம்|சவுண்ட்|சத்தத்தை|சத்தம்|ஒலியை|ஒலி)"
_LIGHT = r"(?:(?:screen\s+)?brightness|screen\s+light|பிரைட்னஸ்|பிரைட்னெஸ்|வெளிச்சத்தை|வெளிச்சம்)"
_MORE = (
    r"(?:up|increase|raise|higher|louder|brighter|more|koott?u|koott?idu|yeth?thidu|kooda|kuuda|jaast?h?i|"
    r"adhigam|athigam|yeth?th?u|ஏத்து|ஏற்று|கூட்டு|கூட|அதிகம்|அதிகமாக்கு|அதிகப்படுத்து|ஜாஸ்தி)"
)
_LESS = (
    r"(?:down|decrease|reduce|lower|quieter|softer|dim|dimmer|less|kammi|"
    r"k[ou]rai(?:chu|chidu|chudu|du|yu)?|குறை|குறைச்சு|குறைத்து|கம்மி)"
)
_BIT = r"(?:\s+(?:a\s+(?:bit|little)|konjam|கொஞ்சம்|please))*"
_NUMBER = r"(?P<n>\d{1,3})\s*(?:%|percent|per\s?cent|சதவீதம்|பர்சென்ட்)?"


def _level(what: str, name: str) -> list[tuple[re.Pattern[str], str]]:
    english_up = r"(?:increase|raise|turn\s+up|boost)"
    english_down = r"(?:decrease|reduce|lower|turn\s+down|dim)"
    forms = [
        (rf"(?:set|put|turn|make|change|keep)?\s*(?:the\s+)?{name}\s+(?:level\s+)?"
         rf"(?:to\s+|at\s+|up\s+to\s+|down\s+to\s+)?{_NUMBER}(?:\s*(?:ku|kku|க்கு|ல|la))?"
         rf"(?:\s+{_DO})?", "to"),
        (rf"(?:{english_up}|{english_down})\s+(?:the\s+)?{name}\s+to\s+{_NUMBER}", "to"),
        (rf"{english_up}\s+(?:the\s+)?{name}(?:\s+by\s+{_NUMBER})?{_BIT}", "up"),
        (rf"{english_down}\s+(?:the\s+)?{name}(?:\s+by\s+{_NUMBER})?{_BIT}", "down"),
        (rf"(?:turn\s+)?(?:the\s+)?{name}(?:[ -]?(?:ah|a|ai))?{_BIT}\s+{_MORE}(?:\s+{_DO})?{_BIT}",
         "up"),
        (rf"(?:turn\s+)?(?:the\s+)?{name}(?:[ -]?(?:ah|a|ai))?{_BIT}\s+{_LESS}(?:\s+{_DO})?{_BIT}",
         "down"),
        (rf"(?:set\s+|turn\s+)?(?:the\s+)?{name}\s+(?:to\s+)?(?:max(?:imum)?|full)(?:\s+{_DO})?",
         "full"),
    ]  # fmt: skip
    return [(re.compile(form, re.I), f"{what} {kind}") for form, kind in forms]


_LEVELS = [*_level("volume", _VOLUME), *_level("brightness", _LIGHT)]

_THE_SOUND = rf"(?:the\s+|my\s+)?(?:{_VOLUME}|pc|computer|laptop|speakers?)"
_MUTE = re.compile(
    rf"mute(?:\s+{_THE_SOUND})?(?:\s+{_DO})?|{_VOLUME}\s*(?:ah|a)?\s+(?:mute|off|ஆஃப்|ஆப்|மியூட்)"
    rf"(?:\s+{_DO})?|turn\s+off\s+(?:the\s+)?{_VOLUME}|மியூட்(?:\s+{_DO})?",
    re.I,
)
_UNMUTE = re.compile(
    rf"un-?mute(?:\s+{_THE_SOUND})?(?:\s+{_DO})?|{_VOLUME}\s*(?:ah|a)?\s+(?:unmute|on|ஆன்)"
    rf"(?:\s+{_DO})?|turn\s+on\s+(?:the\s+)?{_VOLUME}|அன்மியூட்(?:\s+{_DO})?",
    re.I,
)
_MUSIC = (
    r"(?:music|songs?|track|media|video|paa?tt?[ua]|padal|மியூசிக்|மியூசிக்கை|பாட்டு|பாட்டை|"
    r"பாடல்|பாடலை|வீடியோ|வீடியோவை)"
)
_KEYS = (
    (re.compile(
        rf"(?:play|pause|resume|continue|stop)\s+(?:the\s+|this\s+|my\s+)?{_MUSIC}|"
        rf"{_MUSIC}(?:\s*(?:ah|a))?\s+(?:play|pause|resume|stop|niru(?:th|dh)+(?:u|idu|unga)|பாஸ்|ப்ளே|பிளே|நிறுத்து)"
        rf"(?:\s+{_DO})?", re.I), "play_pause"),
    (re.compile(
        rf"(?:play\s+(?:the\s+)?|go\s+to\s+the\s+)?(?:next|adutha|அடுத்த)\s+{_MUSIC}(?:\s+(?:play\s+)?{_DO})?|"
        rf"skip\s+(?:the\s+|this\s+)?{_MUSIC}|{_MUSIC}\s+(?:skip|change|maathu|மாத்து|மாற்று)(?:\s+{_DO})?",
        re.I), "next"),
    (re.compile(
        rf"(?:play\s+(?:the\s+)?|go\s+(?:back\s+)?to\s+the\s+)?(?:previous|last|mundhina|munthaiya|"
        rf"முந்தைய|முந்தின)\s+{_MUSIC}(?:\s+(?:play\s+)?{_DO})?", re.I), "previous"),
)  # fmt: skip

_ALL = re.compile(
    rf"(?:minimi[sz]e|hide)\s+(?:all|everything|all\s+(?:the\s+|my\s+)?windows)|"
    rf"show\s+(?:me\s+)?(?:the\s+)?desktop|(?:ellaa?|all)\s+windows?(?:\s*(?:ayum|um))?\s+minimi[sz]e"
    rf"(?:\s+{_DO})?|(?:எல்லா|அனைத்து)\s+(?:விண்டோ\S*|சாளர\S*)\s+(?:மினிமைஸ்|குறை|சிறிதாக்கு|சுருக்கு)(?:\s+{_DO})?",
    re.I,
)
_NAME = r"(?P<a>[^,.;!?]{2,40}?)"
_THE = r"(?:the\s+|my\s+)?"
_ITS = r"(?:\s+(?:windows?|app|application|program))?"
_AH = r"(?:\s*-?(?:ah|ai|ஐ))?"
_WINDOWS = (
    (re.compile(
        rf"(?:minimi[sz]e|hide)\s+{_THE}{_NAME}{_ITS}|"
        rf"(?P<b>.{{2,40}}?){_ITS}{_AH}\s+(?:minimi[sz]e|மினிமைஸ்)\s+{_DO}", re.I), "minimise"),
    (re.compile(
        rf"(?:restore|maximi[sz]e|bring\s+back)\s+{_THE}{_NAME}{_ITS}|bring\s+{_THE}(?P<c>.{{2,40}}?)"
        rf"{_ITS}\s+back|(?P<b>.{{2,40}}?){_ITS}{_AH}\s+(?:restore|maximi[sz]e)\s+{_DO}", re.I),
     "restore"),
    (re.compile(
        rf"(?:switch|go|change|move|jump)\s+(?:back\s+)?to\s+{_THE}{_NAME}{_ITS}|"
        rf"(?P<b>.{{2,40}}?){_ITS}\s*-?(?:ku|kku|க்கு)\s+(?:switch\s+{_DO}|maaru|maru|po|மாறு|போ|"
        rf"ஸ்விட்ச்\s+{_DO})", re.I), "switch"),
    (re.compile(
        rf"(?:close|quit|exit|shut)\s+(?:down\s+)?{_THE}{_NAME}{_ITS}|"
        rf"(?P<b>.{{2,40}}?){_ITS}{_AH}\s+(?:(?:close|quit|க்ளோஸ்|குளோஸ்)\s+{_DO}|moodu|மூடு|மூடவும்)",
        re.I), "close"),
)  # fmt: skip

_PAGE_NAMES = {
    "": "", "windows": "", "pc": "", "system": "", "bluetooth": "bluetooth", "ப்ளூடூத்": "bluetooth",
    "wifi": "network-wifi", "wi-fi": "network-wifi", "wi fi": "network-wifi", "வைஃபை": "network-wifi",
    "network": "network-status", "internet": "network-status", "display": "display",
    "screen": "display", "brightness": "display", "night light": "nightlight", "sound": "sound",
    "volume": "sound", "audio": "sound", "notification": "notifications",
    "notifications": "notifications", "power": "powersleep", "sleep": "powersleep",
    "battery": "batterysaver", "storage": "storagesense", "apps": "appsfeatures",
    "installed apps": "appsfeatures", "default apps": "defaultapps", "startup": "startupapps",
    "startup apps": "startupapps", "update": "windowsupdate", "windows update": "windowsupdate",
    "personalisation": "personalization", "personalization": "personalization",
    "wallpaper": "personalization", "date and time": "dateandtime", "time": "dateandtime",
    "language": "regionlanguage", "mouse": "mousetouchpad", "touchpad": "mousetouchpad",
    "microphone": "privacy-microphone", "microphone privacy": "privacy-microphone",
}  # fmt: skip
_OPEN_VERB = r"(?:open|show(?:\s+me)?|go\s+to|launch|start)"
_OPEN_AFTER = (
    rf"(?:open(?:\s+{_DO})?|th[io]ra(?:ndhu)?(?:\s+kaa?ttu)?|kaa?ttu|காட்டு|ஓபன்(?:\s+{_DO})?|திற)"
)
_SETTINGS = (
    re.compile(
        rf"{_OPEN_VERB}\s+(?:the\s+|my\s+)?(?P<p>.*?)\s*(?:settings?(?:\s+page)?|செட்டிங்ஸ்)", re.I
    ),
    re.compile(rf"(?P<p>.*?)\s*(?:settings?|செட்டிங்ஸ்)\s*-?(?:ah|a|ai)?\s+{_OPEN_AFTER}", re.I),
)

_SITE_NAMES = {
    "google": "google", "கூகுள்": "google", "கூகிள்": "google", "youtube": "youtube",
    "you tube": "youtube", "யூடியூப்": "youtube", "யூட்யூப்": "youtube", "யூடியூபில்": "youtube",
    "யூட்யூபில்": "youtube", "கூகுளில்": "google", "கூகிளில்": "google",
    "github": "github", "git hub": "github", "கிட்ஹப்": "github",
    "stack overflow": "stackoverflow", "stackoverflow": "stackoverflow", "wikipedia": "wikipedia",
    "விக்கிபீடியா": "wikipedia", "google maps": "maps", "maps": "maps", "gmail": "gmail",
    "google drive": "drive", "the web": "google", "the internet": "google", "web": "google",
    "internet": "google", "online": "google", "chrome": "google", "the browser": "google",
}  # fmt: skip
_SITE = "(?P<s>" + "|".join(sorted(map(re.escape, _SITE_NAMES), key=len, reverse=True)) + ")"
_IN = r"(?:\s*-?\s*(?:la|le|il|ல|லே|இல்))?"
_WORDS = r"(?P<w>(?!th[io]ra)\S.*?)"  # "chrome thorandhu kaattu" opens it
_LOOK = (
    r"(?:search|find|thedu|theadu|தேடு|தேடுங்க|சர்ச்|play|ப்ளே|podu|போடு|paaru|kaattu|காட்டு|"
    r"google)"
)
_FOR = r"(?:\s+(?:for|about|ah|patti|பற்றி))?"
_SEARCHES = (
    re.compile(rf"(?:search|look){_FOR}\s+{_WORDS}\s+(?:on|in|using|with)\s+{_SITE}", re.I),
    re.compile(rf"(?:play|find|watch|show\s+me)\s+{_WORDS}\s+(?:on|in)\s+{_SITE}", re.I),
    re.compile(rf"(?:search|check)\s+(?:on\s+|in\s+)?{_SITE}\s+(?:for|about)\s+{_WORDS}", re.I),
    re.compile(rf"(?:go\s+to|open)\s+{_SITE}\s+(?:and\s+)?(?:then\s+)?(?:search|look|play)"
               rf"(?:\s+for)?\s+{_WORDS}", re.I),
    re.compile(rf"(?:on|in)\s+{_SITE},?\s+(?:search|look|find|play)(?:\s+for)?\s+{_WORDS}", re.I),
    re.compile(rf"{_SITE}{_IN}\s+(?:open\s+{_DO}\s+)?{_WORDS}\s+{_LOOK}(?:\s+{_DO})?", re.I),
    re.compile(rf"{_WORDS}\s+{_SITE}{_IN}\s+{_LOOK}(?:\s+{_DO})?", re.I),
    re.compile(rf"{_SITE}\s+search{_FOR}\s+{_WORDS}", re.I),
)  # fmt: skip
_SEARCH_HERE = (
    re.compile(rf"(?:search|google)(?:\s+(?:for|about))?\s+{_WORDS}(?:\s+for\s+me)?", re.I),
    re.compile(rf"{_WORDS}\s+(?:search|google|சர்ச்|தேடு)(?:\s+{_DO})?", re.I),
)
_HOMES = (
    re.compile(rf"{_OPEN_VERB}\s+(?:the\s+)?{_SITE}(?:\s+(?:website|site|page))?", re.I),
    re.compile(rf"{_SITE}{_AH}\s+{_OPEN_AFTER}", re.I),
)
_DOCS = re.compile(
    r"(?:open|show(?:\s+me)?|go\s+to|find)\s+(?:the\s+)?(?P<t>[\w.+#]+(?:\s[\w.+#]+)?)\s+"
    r"(?:docs|documentation|reference|manual)(?:\s+(?:for|about)\s+(?P<w>.+))?|"
    rf"(?P<u>[\w.+#]+)\s+(?:docs|documentation)\s+{_OPEN_AFTER}",
    re.I,
)
_TOPICS = {"js": "javascript", "html": "javascript", "css": "javascript", "mdn": "javascript",
           "ts": "typescript", "postgres": "postgresql", "sql": "postgresql",
           "reactjs": "react"}  # fmt: skip
_TYPED = re.compile(
    rf"(?:{_OPEN_VERB}|visit)\s+(?:the\s+)?(?:website\s+|site\s+|page\s+|link\s+)?(?P<u>\S+)|"
    rf"(?P<v>\S+)\s+{_OPEN_AFTER}",
    re.I,
)
_BROWSER = (
    r"(?P<b>(?:google\s+)?chrome|(?:microsoft\s+)?edge|firefox|brave|opera|(?:the\s+|my\s+)?browser|"
    r"குரோம்|க்ரோம்|பிரவுசர்)"
)
_FIRST = re.compile(
    rf"(?:open\s+(?:up\s+)?{_BROWSER}(?:\s*,\s*|\s+)(?:and\s+then\s+|and\s+|then\s+)?|"
    rf"{_BROWSER.replace('?P<b>', '?P<c>')}{_AH}\s+(?:open\s+(?:panni|pannittu|pannitu|pannu)|"
    rf"thirandhu|ஓபன்\s+(?:பண்ணி|பண்ணிட்டு)|திறந்து)\s*,?\s+)(?P<rest>.+)",
    re.I,
)
_LAST = re.compile(rf"(?P<rest>.+?)\s+(?:in|on|using|with)\s+{_BROWSER}", re.I)


_CONTROL = re.compile(
    rf"\b(?:{_VOLUME}|{_LIGHT}|{_MUSIC}|{_BROWSER.replace('?P<b>', '?:')}|satham\w*|sattham\w*|"
    r"velicham\w*|loud|quiet|display|screen|windows?|settings?|youtube|google|github|wikipedia|"
    r"wi-?fi|bluetooth|charge|focus|pending)\b|"
    r"சத்த|ஒலி|சவுண்ட்|வெளிச்ச|திரை|பாட்டு|பாடல்|யூடியூப|யூட்யூப|கூகு|விண்டோ|செட்டிங்ஸ்|சார்ஜ்|வேலை",
    re.I,
)


def names_a_control(text: str) -> bool:
    """Whether it speaks of something here at all, in whatever words."""
    return _CONTROL.search(text) is not None


_SIMPLE: dict[str, Desktop] = {
    "volume_up": Level("volume", None, 10), "volume_down": Level("volume", None, -10),
    "brightness_up": Level("brightness", None, 10),
    "brightness_down": Level("brightness", None, -10),
    "mute": Mute(True), "unmute": Mute(False), "play_pause": Press("play_pause"),
    "next_track": Press("next"), "previous_track": Press("previous"),
    "minimise_all": MinimiseAll(),
}  # fmt: skip
_AMOUNT = re.compile(r"(?<!\d)(\d{1,3})(?!\d)")
_NAMED_SITE = re.compile(rf"(?<!\w){_SITE}", re.I)


def sorted_desktop(kind: str, what: str, said: str) -> Desktop | None:
    """What a model took ``said`` for. A number and a website come from the owner's words only."""
    if (simple := _SIMPLE.get(kind)) is not None:
        amount = _AMOUNT.search(said)
        if isinstance(simple, Level) and amount is not None:
            return Level(simple.what, int(amount[1])) if int(amount[1]) <= 100 else None
        return simple
    if kind == "windows_settings":
        name = re.sub(r"\s*settings?(?:\s+page)?$", "", what.casefold()).strip()
        page = _PAGE_NAMES.get(name)
        return None if page is None else SettingsPage(page)
    if kind in ("close_program", "minimise_program") and what:
        return Window("close" if kind == "close_program" else "minimise", what)
    if kind == "web_search":
        found = _NAMED_SITE.search(said)
        site = _SITE_NAMES[found["s"].casefold()] if found else "google"
        words = _words(_NAMED_SITE.sub(" ", what))
        return Page(site, words) if words and SITES[site].search else None
    return None


def desktop(text: str) -> Desktop | None:
    asked = plain_request(text).strip(" .!?")
    if not asked or len(asked) > 260 or "\n" in asked:
        return None
    for pattern, kind in _LEVELS:
        if match := pattern.fullmatch(asked):
            return _how_much(kind, match.groupdict().get("n"))
    if _MUTE.fullmatch(asked):
        return Mute(True)
    if _UNMUTE.fullmatch(asked):
        return Mute(False)
    for pattern, key in _KEYS:
        if pattern.fullmatch(asked):
            return Press(key)
    if _ALL.fullmatch(asked):
        return MinimiseAll()
    for pattern in _SETTINGS:
        if match := pattern.fullmatch(asked):
            page = _PAGE_NAMES.get(match["p"].casefold().strip())
            if page is not None:
                return SettingsPage(page)
    if (page_asked := _page(asked)) is not None:
        return page_asked
    for pattern, what in _WINDOWS:
        if match := pattern.fullmatch(asked):
            name = next(v for v in match.groupdict().values() if v)
            return Window(what, name.strip())
    return None


def _how_much(kind: str, number: str | None) -> Level | None:
    what, way = kind.split(" ")
    if way == "full":
        return Level(what, 100)
    if way == "to":
        return Level(what, int(number or 0)) if int(number or 0) <= 100 else None
    by = min(int(number), 100) if number else 10
    return Level(what, None, by if way == "up" else -by)


def _page(asked: str) -> Page | None:
    if (match := _FIRST.fullmatch(asked)) is not None:
        browser = match["b"] or match["c"]
        page = _site(match["rest"].strip()) or _any_search(match["rest"].strip())
        return Page(page.site, page.words, _which(browser)) if page else None
    if (page := _site(asked)) is not None:
        return page
    if (match := _LAST.fullmatch(asked)) is not None:
        page = _site(match["rest"]) or _any_search(match["rest"])
        return Page(page.site, page.words, _which(match["b"])) if page else None
    return None


def _which(browser: str) -> str:
    return "" if browser.casefold().endswith("browser") else browser


def _site(asked: str) -> Page | None:
    for pattern in _SEARCHES:
        if match := pattern.fullmatch(asked):
            site = _SITE_NAMES[match["s"].casefold()]
            words = _words(match["w"])
            if words and SITES[site].search:
                return Page(site, words)
    for pattern in _HOMES:
        if match := pattern.fullmatch(asked):
            name = match["s"].casefold()
            if name not in ("chrome", "the browser", "internet", "the internet", "web", "online"):
                return Page(_SITE_NAMES[name])
    if match := _DOCS.fullmatch(asked):
        topic = (match["t"] or match["u"]).casefold()
        site = _TOPICS.get(topic, topic)
        about = _words(match["w"] or "")
        if site in SITES and (not about or SITES[site].search):
            return Page(site, about)
        return Page("google", f"{topic} documentation {about}".strip())
    if match := _TYPED.fullmatch(asked):
        typed = (match["u"] or match["v"]).strip(".,")
        if "." in typed and typed_address(typed) is not None:
            return Page(ADDRESS, typed)
    return None


def search_here(text: str) -> Page | None:
    """ "Search for Python tutorials", without saying where. Asked last: files come first."""
    return _any_search(plain_request(text).strip(" .!?"))


def _any_search(asked: str) -> Page | None:
    for pattern in _SEARCH_HERE:
        if (match := pattern.fullmatch(asked)) and (words := _words(match["w"])):
            return Page("google", words)
    return None


def _words(said: str) -> str:
    said = re.sub(r"\s+(?:ah|nu|னு|பற்றி|patti)$", "", said.strip(" ,\"'“”"), flags=re.I)
    return " ".join(said.split())
