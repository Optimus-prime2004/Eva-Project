"""Requests worded the way people talk: word by word, and only when every word is known."""

from __future__ import annotations

import time
from datetime import UTC, datetime

import pytest

from eva.core.ai.intents import Intent, recognise
from eva.core.assistant.controls import (
    Level,
    MinimiseAll,
    Mute,
    Page,
    Press,
    SettingsPage,
)
from eva.core.assistant.desktop import desktop
from eva.core.assistant.finding import finding
from eva.core.assistant.loosely import hinted, loose, plainer, wished_for
from eva.core.assistant.phrases import reminder_in_english
from eva.core.assistant.planning import Agenda, Focus, Pending, Save, Show, planned

UP, DOWN = Level("volume", None, 10), Level("volume", None, -10)
BRIGHTER, DARKER = Level("brightness", None, 10), Level("brightness", None, -10)
NOW = datetime(2026, 12, 21, 3, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("said", "wanted"),
    [
        ("konjam volume yethu", UP),
        ("satham adhigama irukku, konjam korachidu", DOWN),
        ("audio kekkala, konjam increase pannu", UP),
        ("brightness konjam yethi vidu", BRIGHTER),
        ("volume ah 40 ku maathu", Level("volume", 40)),
        ("indha song pidikala, vera podu", Press("next")),
        ("padal nikkattum", Press("play_pause")),
        ("munnadi vandha song podu", Press("previous")),
        ("இந்த பாடல் வேண்டாம், அடுத்தது போடு", Press("next")),
        ("romba sathama irukku, konjam korai", DOWN),
        ("ella windows um keezha anuppu", MinimiseAll()),
        ("audio kammiya irukku, yethi vai", UP),
        ("volume ah irubadhu percent vai", Level("volume", 20)),
        ("sound 15 vachidu", Level("volume", 15)),
        ("brightness kammi pannidu", DARKER),
        ("audio ah mute la podu", Mute(True)),
        ("mute eduthu vidu", Mute(False)),
        ("adutha song ku po", Press("next")),
        ("indha padal konjam niruthi vai", Press("play_pause")),
        ("pona song podu", Press("previous")),
        ("ellathaiyum minimise pannu", MinimiseAll()),
        ("sound settings ku po", SettingsPage("sound")),
    ],
)
def test_a_control_asked_for_in_loose_words(said, wanted):
    """The strict rules may act at once; what only the loose ones know never may."""
    assert (loose(said) or desktop(said)) == wanted


@pytest.mark.parametrize(
    ("said", "wanted"),
    [
        ("satham romba adhigama irukku", DOWN),
        ("display romba bright ah irukku", DARKER),
        ("brightness pathala", BRIGHTER),
        ("volume romba kammiya irukku", UP),
        ("சவுண்ட் ரொம்ப அதிகமா இருக்கு", DOWN),
        ("வெளிச்சம் பத்தல", BRIGHTER),
        ("display iruttaa irukku", BRIGHTER),
        ("ஸ்கிரீன் ரொம்ப வெளிச்சமா இருக்கு", DARKER),
    ],
)
def test_a_complaint_is_only_a_hint(said, wanted):
    """It says what is wrong and not what to do, so it is never done without asking."""
    assert desktop(said) is None
    assert hinted(said) == wanted


@pytest.mark.parametrize(
    "said",
    [
        "sound nalla irukku", "screen romba perusa irukku", "volume yethadha", "volume maathadha",
        "light bill romba adhigam", "sound and brightness increase pannu", "anirudh song podu",
        "song nalla irukku", "volume 400 ku maathu", "volume", "indha song", "screen maathu",
        "phone volume yethu nu sollu", "volume yethi korachidu", "padal nikkattum adutha podu",
        "how does the volume increase", "பாடல் நல்லா இருக்கு", "why is the screen so bright",
    ],
)  # fmt: skip
def test_what_is_not_known_word_by_word_is_left_alone(said):
    assert desktop(said) is None and loose(said) is None
    assert hinted(said) is None


@pytest.mark.parametrize(
    "said",
    [
        # refused
        "volume kuraikadha", "volume koraikkadha", "volume yethudha", "volume yethadhe",
        "mute edukadha", "next song vendam", "adutha paattu vendam", "அடுத்த பாட்டு வேண்டாம்",
        "indha song vendam", "sound increase pannadha", "paattu niruthadha", "சத்தம் குறைக்காதே",
        # asked
        "volume koraikanuma", "volume korachiya", "paattu niruthanuma", "mute edukanuma",
        "volume adhigama irukka", "brightness kammi pannalama",
        # told
        "volume kuraichuten", "paattu niruthiten", "volume yethitten", "volume increase pannitten",
        "brightness kammi pannittaan",
        # something else with a number
        "screen 2 la podu", "display 2 set pannu", "light 2 podu", "screen 2 maathu",
    ],
)  # fmt: skip
def test_a_refusal_a_question_or_news_is_no_request(said):
    assert desktop(said) is None and loose(said) is None and hinted(said) is None


def test_another_song_instead_of_this_one():
    assert loose("indha song vendam vera podu") == Press("next")
    assert loose("brightness 40 ku maathu") == Level("brightness", 40)
    assert loose("screen 40 percent vai") == Level("brightness", 40)


@pytest.mark.parametrize(
    ("said", "plain"),
    [
        ("firefox thevai illa, moodidu", "firefox moodu"),
        ("display settings enga irukku, open pannu", "display settings open pannu"),
        ("letter type pannanum, notepad open pannu", "notepad open pannu"),
        ("bluetooth on pannanum, settings kaattu", "bluetooth settings kaattu"),
        ("telegram ah konjam open pannen", "telegram ah open pannu"),
        ("telegram ah open pannitu vaa", "telegram ah open pannu"),
        ("telegram open panna mudiyuma", "telegram open pannu"),
        ("thalai valikuthu, volume kammi pannidu", "volume kammi pannu"),
    ],
)
def test_a_reason_and_polite_endings_are_taken_off(said, plain):
    assert plainer(said) == plain


@pytest.mark.parametrize(
    "said",
    [
        "open chrome",
        "naalaiku office leave",
        "chrome open pannadha",
        "if it rains, open it",
        "mazhai vandha, volume kammi pannu",
        "when he calls, volume kammi pannu",
        "padam mudinjadhum, volume kammi pannu",
        "10 minutes kazhichu, volume kammi pannu",
        "5 manikku, volume kammi pannu",
        "avan varumbodhu, volume kammi pannu",
        "raathiri 10 manikku, brightness kammi pannu",
        "மழை வந்தா, சத்தம் குறை",
        "whenever he calls, volume kammi pannu",
        "unless i call, volume kammi pannu",
        "in ten minutes, volume kammi pannu",
        "Ravi kitta sollu, volume kammi pannu",
        "5 manikku poganum, chrome open pannu",
        "chrome moodanum, open pannu",
    ],
)
def test_other_sentences_stay_as_they_are(said):
    assert plainer(said) == said


@pytest.mark.parametrize(
    ("said", "name"),
    [
        ("naan firefox use pannanum", "firefox"),
        ("telegram aarambi", "telegram"),
        ("enakku notepad venum", "notepad"),
        ("notepad ah start pannitu vaa", "notepad"),
        ("எனக்கு பிரவுசர் வேணும்", "பிரவுசர்"),
        ("konjam notepad eduthu kudu", "notepad"),
        ("telegram la message pakkanum", "telegram"),
        ("notepad venuma", None),
        ("notepad start pannitaan", None),
        ("notepad aarambichutaanga", None),
        ("notepad start pannadha", None),
        ("notepad use pannanuma", None),
        ("what is notepad", None),
    ],
)
def test_a_program_that_is_wished_for(said, name):
    assert wished_for(said) == name


@pytest.mark.parametrize(
    ("said", "form"),
    [
        ("oru mani nerathula plants ku thanni oothanum remind pannu",
         "remind me to plants ku thanni oothanum in 1 hours"),
        ("rendu nimishathula fan off pannanum nu sollu",
         "remind me to fan off pannanum in 2 minutes"),
        ("25 nimishathula gate moodanum nu sollu", "remind me to gate moodanum in 25 minutes"),
        ("naalaiku kaalaila 8 manikku phone charge panna sollu",
         "remind me to phone charge panna tomorrow at 8:00 am"),
        ("இருபது நிமிஷத்துல கேஸ் அணைக்க சொல்லு", "remind me to கேஸ் அணைக்க in 20 minutes"),
    ],
)  # fmt: skip
def test_told_to_say_something_later(said, form):
    assert reminder_in_english(said) == form
    assert recognise(said) is Intent.REMINDER


@pytest.mark.parametrize(
    "said",
    [
        "8 manikku enna program iruku sollu", "oru kadhai sollu", "akka ku phone panna sollu",
        "naalaiku weather eppadi irukum nu sollu", "5 manikku train iruka sollu",
        "10 manikku enna panna sollu", "oru joke sollu",
        # for somebody else
        "Ravi ku 5 manikku varanum nu sollu", "Ravi ah 5 manikku vara sollu",
        "ரவியை 5 மணிக்கு வர சொல்லு", "ரவிக்கு 5 மணிக்கு வரணும்னு சொல்லு",
        "naalaiku 9 manikku akka ku phone panna sollu", "plumber ah 10 minutes la vara sollu",
        "amma kitta 5 manikku vara sollu", "ravikku 5 manikku poga sollu",
        # questions, conditions, refusals
        "train 5 manikku varuma sollu", "5 mani ku mazhai varuma sollu",
        "30 minutes la mudikka mudiyuma sollu", "5 manikku mazhai vandha sollu",
        "5 manikku ennai ezhuppadha sollu", "10 manikku sapadu podadha sollu",
    ],
)  # fmt: skip
def test_asking_to_be_told_something_is_not_a_reminder(said):
    assert recognise(said) is not Intent.REMINDER


@pytest.mark.parametrize(
    ("said", "wanted"),
    [
        ("shopping list la arisi paruppu podu", Save),
        ("bike number 9876 nu ezhudhi vai", Save),
        ("en tasks ellam kaami", Show),
        ("innum enna velai mudikkala", Pending),
        ("இன்னும் என்ன வேலை பாக்கி இருக்கு", Pending),
        ("innaiku enakku enna ellam irukku", Agenda),
        ("30 nimisham focus pannanum timer vai", Focus),
        ("doctor number maariduchu nu oru note podu", Save),
        ("en pending tasks ellam kaattu", Pending),
        ("mudikkadha work enna irukku", Pending),
        ("முடிக்காத பணி என்ன இருக்கு", Pending),
        ("naalaiku enakku enna plan irukku", Agenda),
        ("arai mani neram focus timer podu", Focus),
    ],
)
def test_lists_and_the_day_in_loose_words(said, wanted):
    assert isinstance(planned(said, NOW, "Asia/Kolkata"), wanted)


@pytest.mark.parametrize("said", ["innaiku enna kizhamai", "இன்னைக்கு என்ன கிழமை"])
def test_which_weekday_it_is(said):
    assert recognise(said) is Intent.TIME


def test_where_a_file_was_put():
    found = finding("invoice pdf enga vachen nu thedu")
    assert found is not None and found.words == "invoice"


def test_a_file_that_may_be_there():
    found = finding("budget nu oru file irukka paaru")
    assert found is not None and found.words == "budget"


@pytest.mark.parametrize(
    ("said", "wanted"),
    [
        ("youtube la guitar lesson irundha kaattu", Page("youtube", "guitar lesson")),
        (
            "google la salem to erode distance paathu sollu",
            Page("google", "salem to erode distance"),
        ),
        ("wikipedia la bharathiyar pathi kaattu", Page("wikipedia", "bharathiyar")),
    ],
)
def test_a_search_without_the_words_around_it(said, wanted):
    assert desktop(said) == wanted


@pytest.mark.parametrize(
    ("said", "time"),
    [("naalaiku madhiyanam 3 manikku shop poganum, marakkama sollu", "tomorrow at 3:00 pm"),
     ("innaiku nite 8 manikku tablet poda sollu", "today at 8:00 pm")],
)  # fmt: skip
def test_more_words_for_the_part_of_the_day(said, time):
    form = reminder_in_english(said)
    assert form is not None and form.endswith(time)


def test_half_an_hour_of_focus():
    assert planned("arai mani neram focus mode vai", NOW, "Asia/Kolkata") == Focus(30)


def test_a_question_about_a_list_adds_nothing():
    assert not isinstance(planned("shopping list la enna podu", NOW, "Asia/Kolkata"), Save)


def test_a_very_long_text_is_not_searched_for_a_time():
    start = time.perf_counter()
    recognise("5 mani " + "a" * 20_000)
    assert time.perf_counter() - start < 0.5
