"""Live information, with made-up answers in the services' own format. Nothing here goes online."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from eva.core.live.asking import Look, asking
from eva.core.live.sources import NO_ANSWER, LiveError, look

NOW = datetime(2026, 12, 30, 7, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("said", "wanted"),
    [
        ("what's the weather in Chennai?", Look("weather", "Chennai")),
        ("weather", Look("weather")),
        ("Eva, how is the weather today", Look("weather")),
        ("will it rain in Kuala Lumpur tomorrow", Look("weather", "Kuala Lumpur")),
        ("Madurai la weather eppadi irukku", Look("weather", "Madurai")),
        ("innaiku mazhai varuma", Look("weather")),
        ("சென்னை ல வானிலை என்ன", Look("weather", "சென்னை")),
        ("latest news", Look("news")),
        ("innaiku enna news", Look("news")),
        ("இன்றைய செய்திகள்", Look("news")),
        ("100 dollars in rupees", Look("money", "USD INR", "100")),
        ("convert 1,500.50 euros to inr", Look("money", "EUR INR", "1500.50")),
        ("exchange rate of ringgit to rupees", Look("money", "MYR INR")),
        ("look up Ada Lovelace on Wikipedia", Look("article", "Ada Lovelace")),
        ("what does wikipedia say about photosynthesis", Look("article", "photosynthesis")),
        ("summarise https://example.org/story", Look("page", "https://example.org/story")),
    ],
)
def test_what_has_to_be_looked_up(said, wanted):
    assert asking(said) == wanted


@pytest.mark.parametrize(
    "said",
    [
        "remind me to check the weather at 5",
        "write a weather app in python",
        "how does a weather forecast work",
        "what is 5 in binary",
        "10 apples in rupees",
        "summarise this text",
        "who are you",
        "news reader app code",
    ],
)
def test_what_has_not(said):
    assert asking(said) is None


class Web:
    def __init__(self, **answers):
        self.answers, self.asked = answers, []

    def __call__(self, url):
        self.asked.append(url)
        for part, answer in self.answers.items():
            if part.replace("_", "") in url.replace("_", ""):
                return answer if isinstance(answer, bytes) else json.dumps(answer).encode()
        raise AssertionError(url)


GEO = {"results": [{"name": "Chennai", "latitude": 13.08784, "longitude": 80.27847,
                    "country": "India", "admin1": "Tamil Nadu"}]}  # fmt: skip
SKY = {
    "current": {"temperature_2m": 28.7, "relative_humidity_2m": 73, "apparent_temperature": 33.7,
                "weather_code": 0},
    "daily": {"weather_code": [51, 3], "temperature_2m_max": [28.8, 28.6],
              "temperature_2m_min": [25.4, 24.6], "precipitation_probability_max": [61, None]},
}  # fmt: skip


def test_the_weather_with_its_source_and_time():
    web = Web(geocoding=GEO, forecast=SKY)
    found = look(Look("weather", "Chennai"), NOW, web)
    assert found.text == (
        "Chennai, Tamil Nadu, India: 29°C and clear now, feels like 34°C, humidity 73%. "
        "Today: 25 to 29°C, drizzle, 61% chance of rain. Tomorrow: 25 to 29°C, cloudy, "
        "0% chance of rain."
    )
    assert (found.source, found.link, found.fetched) == (
        "Open-Meteo",
        "https://open-meteo.com/",
        NOW,
    )
    assert "13.09" in web.asked[1]  # no more exact than a town
    assert (
        look(Look("weather"), NOW, Web(geocoding=GEO, forecast=SKY), "Chennai").text == found.text
    )


@pytest.mark.parametrize("words", ["", "Nowhereville"])
def test_a_place_is_asked_for_and_never_guessed(words):
    with pytest.raises(LiveError):
        look(Look("weather", words), NOW, Web(geocoding={}))


def test_money_says_which_days_rate_it_is():
    web = Web(frankfurter={"base": "USD", "date": "2026-12-29", "rates": {"INR": 93.58}})
    found = look(Look("money", "USD INR", "100"), NOW, web)
    assert found.text.startswith(
        "100 USD is about 9,358.00 INR, at the reference rate of 29 December"
    )


def test_headlines_are_plain_text():
    story = "<!--Dec 28-->A <b><a href='./X'>bridge</a></b> opens in &amp; near Madurai\u202e."
    found = look(Look("news"), NOW, Web(featured={"news": [{"story": story}]}))
    assert "- A bridge opens in & near Madurai ." in found.text
    assert found.link.startswith("https://en.wikipedia.org/")


def test_an_article():
    web = Web(
        search={"pages": [{"key": "Ada_Lovelace"}]},
        summary={
            "type": "standard",
            "title": "Ada Lovelace",
            "extract": "An English mathematician.",
        },
    )
    found = look(Look("article", "ada & co"), NOW, web)
    assert found.text == "Ada Lovelace: An English mathematician."
    assert found.link == "https://en.wikipedia.org/wiki/Ada_Lovelace"
    assert web.asked[0].endswith("q=ada%20%26%20co")


PAGE = b"""<html><head><title>A garden</title><style>x{}</style></head><body><nav>Home</nav>
<script>evil()</script><h1>Growing tomatoes</h1><p>%s</p></body></html>"""


def test_a_page_gives_only_what_people_read():
    said = b"Tomatoes like sun and a little water every morning. " * 8
    found = look(Look("page", "example.org/garden"), NOW, Web(example=PAGE % said))
    assert found.text.startswith("A garden: ")
    assert "evil" not in found.material and "Home" not in found.material
    assert found.link == "https://example.org/garden"
    with pytest.raises(LiveError, match="hardly any text"):
        look(Look("page", "example.org"), NOW, Web(example=PAGE % b"Sign in"))
    for bad in ("http://localhost/x", "https://192.168.1.1/", "file:///c:/x"):
        with pytest.raises(LiveError):
            look(Look("page", bad), NOW, Web())


@pytest.mark.parametrize(
    "answer",
    [b"<html>", b"[]", b"{}", {"rates": {}}, {"rates": {"INR": "x"}, "date": "2026-12-29"}],
)
def test_a_strange_answer_is_no_answer(answer):
    with pytest.raises(LiveError) as problem:
        look(Look("money", "USD INR"), NOW, Web(frankfurter=answer))
    assert str(problem.value) == NO_ANSWER
