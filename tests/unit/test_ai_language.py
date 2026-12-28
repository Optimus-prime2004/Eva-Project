"""Intents, languages, reminder phrases and secrets: rules only, no model."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from pathlib import Path

import pytest

from eva.core.ai.intents import CLAIM_NOTE, NOT_YET, Intent, claims_action, recognise
from eva.core.ai.language import Language, detect
from eva.core.ai.secrets import find_secrets, is_sensitive, redact
from eva.core.assistant.interpreter import Ask, Propose, RuleInterpreter
from eva.core.assistant.phrases import answer_in_english, reminder_in_english

NOW = datetime(2026, 12, 21, 6, 0, tzinfo=UTC)  # 11:30 in India
ZONE = "Asia/Kolkata"


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("What is the capital of France?", Language.ENGLISH),
        ("Set the volume to 5", Language.ENGLISH),
        ("இன்னைக்கு என்ன வேலை இருக்கு?", Language.TAMIL),
        ("ஈவா, help me", Language.TAMIL),
        ("Eva, ennoda code ah check panni enna problem nu sollu", Language.TANGLISH),
        ("epdi irukka", Language.TANGLISH),
        ("naalaiku meeting iruku", Language.TANGLISH),
        ("Amma called me", Language.ENGLISH),
        ("12345 !!", None),
        ("", None),
    ],
)
def test_language(text: str, language: Language | None) -> None:
    assert detect(text) is language


@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("Why is the sky blue?", Intent.CONVERSATION),
        ("How do I write a polite email to my landlord?", Intent.CONVERSATION),
        ("What is WhatsApp?", Intent.CONVERSATION),
        ("Eva, can you please open Notepad", Intent.OPEN_APP),
        ("open an account", Intent.CONVERSATION),
        ("run through the plan with me", Intent.CONVERSATION),
        ("start a business", Intent.CONVERSATION),
        ("who invented the battery?", Intent.CONVERSATION),
        ("find the function that saves files in this file", Intent.CONVERSATION),
        ("send an email to Ravi", Intent.EMAIL),
        ("Send a WhatsApp message to Amma", Intent.WHATSAPP),
        ("amma ku whatsapp la message anuppu", Intent.WHATSAPP),
        ("அம்மாவுக்கு வாட்ஸ்ஆப் அனுப்பு", Intent.WHATSAPP),
        ("call the plumber", Intent.CALL),
        ("Ravi ku call pannu", Intent.CALL),
        ("book a train ticket to Madurai", Intent.BOOKING),
        ("add a meeting to my calendar", Intent.CALENDAR),
        ("what's on my screen", Intent.SCREEN),
        ("find the pdf I downloaded", Intent.FILE_SEARCH),
        ("translate good morning to tamil", Intent.TRANSLATE),
        ("how do you say thank you in tamil", Intent.TRANSLATE),
        ("write a python function that adds two numbers", Intent.CODE_WRITE),
        ("explain this code: x = 1", Intent.CODE_EXPLAIN),
        ("ennoda code ah check panni enna problem nu sollu", Intent.CODE_DEBUG),
        ("fix this function", Intent.CODE_DEBUG),
        ("summarise this text: the cat sat", Intent.DOCUMENT),
        ("take a note", Intent.NOTE),
        ("add milk to my to-do list", Intent.TASK),
        ("remember that I like filter coffee", Intent.REMEMBER),
        ("what do you remember about me", Intent.MEMORIES),
        ("forget this conversation", Intent.FORGET),
        ("how much battery is left", Intent.SYSTEM),
        ("what time is it?", Intent.TIME),
        ("mani enna", Intent.TIME),
        ("naalaiku kaalaila 8 maniku gnabagam paduthu", Intent.REMINDER),
        ("நாளை காலை 8 மணிக்கு நினைவூட்டு", Intent.REMINDER),
    ],
)
def test_intent(text: str, intent: Intent) -> None:
    assert recognise(text) is intent


def test_every_missing_capability_says_that_nothing_was_done() -> None:
    for missing in NOT_YET.values():
        assert "isn't available in this version of Eva, so nothing was done" in missing.reply


@pytest.mark.parametrize(
    ("text", "form"),
    [
        (
            "naalaiku kaalaila 8 maniku amma ku call panna gnabagam paduthu",
            "remind me to amma ku call panna tomorrow at 8:00 am",
        ),
        ("maalai 5.30 maniku walk poga remind pannu", "remind me to walk poga at 5:30 pm"),
        (
            "10 nimishathula stove off panna gnabagam paduthu",
            "remind me to stove off panna in 10 minutes",
        ),
        (
            "நாளை காலை 9 மணிக்கு மருந்து சாப்பிட நினைவூட்டு",
            "remind me to மருந்து சாப்பிட tomorrow at 9:00 am",
        ),
        (
            "raathiri 9 maniku door lock panna remind pannu",
            "remind me to door lock panna at 9:00 pm",
        ),
        ("set a reminder for 5 pm to call mum", "remind me to call mum at 5:00 pm"),
        (
            "reminder: pay rent tomorrow at 10 am",
            "remind me to pay rent tomorrow at 10:00 am",
        ),
        ("don't let me forget to buy milk at 6 pm", "remind me to buy milk at 6:00 pm"),
        (
            "tomorrow remind me to water plants at 9 am",
            "remind me to water plants tomorrow at 9:00 am",
        ),
    ],
)  # fmt: skip
def test_reminder_phrases(text: str, form: str) -> None:
    assert reminder_in_english(text) == form
    assert isinstance(RuleInterpreter().interpret(form, NOW, ZONE, None), Propose)


def test_an_unclear_time_is_asked_about_and_never_guessed() -> None:
    form = reminder_in_english("5 maniku veetuku poga gnabagam paduthu")
    assert form is not None
    asked = RuleInterpreter().interpret(form, NOW, ZONE, None)
    assert isinstance(asked, Ask) and asked.question == "5 AM or 5 PM?"
    late = reminder_in_english("raathiri 12 maniku backup check panna remind pannu")
    assert late is not None and isinstance(RuleInterpreter().interpret(late, NOW, ZONE, None), Ask)


def test_no_reminder_phrase_in_ordinary_text() -> None:
    assert reminder_in_english("naalaiku enna velai iruku") is None


@pytest.mark.parametrize(
    ("text", "form"),
    [
        ("maalai", "pm"),
        ("naalaiku kaalai 8 mani", "tomorrow at 8:00 am"),
        ("20 nimisham kazhichu", "in 20 minutes"),
        ("theriyala", None),
        ("naalaiku amma varanga", None),
    ],
)
def test_answers_about_time(text: str, form: str | None) -> None:
    assert answer_in_english(text) == form


# Made-up values with the right shape. None of them opens anything.
SECRETS = [
    'password = "hunter22!"',
    "DB_PASSWORD=s3cr3tvalue",
    '"apiKey": "abcd1234efgh"',
    "AKIA" + "ABCDEFGHIJKLMNOP",
    "ghp_" + "a1B2" * 9,
    "https://user:pa55word@example.test/repo",
    "-----BEGIN PRIVATE KEY-----\nMIIabc\n-----END PRIVATE KEY-----",
    "my PIN is 4821",
    "card 4111 1111 1111 1111",
    "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.c2lnbmF0dXJl",
    "ABCD2-EFGH3-JKLM4-NPQR5-STUV6",
    "2341 2341 2346",
]


@pytest.mark.parametrize("text", SECRETS)
def test_secrets_are_found_removed_and_never_remembered(text: str) -> None:
    clean, count = redact(f"before {text} after")
    assert count >= 1 and "removed]" in clean
    assert clean.startswith("before ") and clean.endswith(" after")
    assert not find_secrets(clean)
    assert is_sensitive(text)


@pytest.mark.parametrize(
    "text",
    [
        "I like filter coffee",
        "Call me at 5 pm on 2026-12-21",
        "The invoice number is 4821",
        "total = price * quantity",
        "I work from Coimbatore",
    ],
)
def test_ordinary_text_is_left_alone(text: str) -> None:
    assert redact(text) == (text, 0) and not is_sensitive(text)


def test_talk_about_a_password_is_not_remembered_even_without_one() -> None:
    assert is_sensitive("my password is my dog's name")


@pytest.mark.parametrize(
    ("reply", "claims"),
    [
        ("I've sent the email to Ravi.", True),
        ("I have booked your ticket.", True),
        ("I'll remind you at 5 pm.", True),
        ("Ravi ku message anuppitten.", True),
        ("You could send it yourself.", False),
        ("I have a few ideas.", False),
        ("The function returns the sum.", False),
    ],
)
def test_a_reply_that_claims_an_action_is_noticed(reply: str, claims: bool) -> None:
    assert claims_action(reply) is claims
    assert "has not done anything" in CLAIM_NOTE


@pytest.mark.parametrize(
    "code",
    [
        "token = next(tokens)",
        "self.token = token",
        "const password = req.body.password;",
        "password = self._password",
        "connect(user=user, password=password)",
        "token_count = 12345",
        "tokenizer = AutoTokenizer.from_pretrained('x')",
        "secretary: Anita",
        "secret_key = settings.SECRET_KEY",
        "const token = localStorage.getItem('token');",
        "String password = scanner.nextLine();",
        "maxTokenLength: 4096",
        "password = getpass.getpass()",
        "passwordField = new PasswordField();",
        "api_key = os.environ['API_KEY']",
        "pin=draw.solid(arc(0.0005, 0.026)),",
    ],
)
def test_ordinary_code_holds_no_secret(code: str) -> None:
    assert redact(code, source=True) == (code, 0)


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ('{"password":"a\\"bcdef"}', "bcdef"),
        ('passwords = ["abc12345", "def67890"]', "def67890"),
        ("passwords:\n  - abc12345\n  - def67890\nname: x", "def67890"),
        ("DefaultEndpointsProtocol=https;AccountKey=abc123def456ghi==;", "abc123def456ghi"),
        ("curl -u admin:S3cretPw https://example.test", "S3cretPw"),
        ("Use the token abc123def for the build", "abc123def"),
        ('token = decode("hunter22abc")', "hunter22abc"),
        ("password = Tr0ub4dor.and.three", "Tr0ub4dor"),
        ("password: correct.horse", "correct.horse"),
        ("DB_PASSWORD=hunter2(x)", "hunter2"),
        ("password=letmein", "letmein"),
        ("POSTGRES_PASSWORD: supersecret", "supersecret"),
        ("spring.datasource.password=mysecret", "mysecret"),
        ("JWT_SECRET=secretkey", "secretkey"),
        ("password: MyCat(2019)", "MyCat"),
        ("DB_PASS=Blue[Sky]99", "Sky"),
        ("api_key: data.kq8x7z2m", "kq8x7z2m"),
        ("password: (hunter2)", "hunter2"),
        ("password_hint: hunter2abc", "hunter2abc"),
        ("token_type: bearer9x8y7z", "bearer9x8y7z"),
        ("tokenizer_key=abcd1234", "abcd1234"),
    ],
)
def test_more_ways_to_write_a_secret(text: str, secret: str) -> None:
    clean, count = redact(text)
    assert count >= 1 and secret not in clean


@pytest.mark.parametrize(
    "text", ["password: MyCat('x2019')", "api_key: data.kq8x7z2m", "token = env.abc123def456"]
)
def test_a_value_with_digits_is_no_code_even_in_a_source_file(text: str) -> None:
    assert redact(text, source=True)[1] == 1


@pytest.mark.parametrize("value", ["token" * 6000 + "!", "a(" + ")" * 30_000 + "!", "a." * 15_000])
def test_a_long_value_is_not_looked_at_for_long(value: str) -> None:
    began = time.perf_counter()
    redact(f"password = {value}", source=True)
    assert time.perf_counter() - began < 0.5


def test_a_login_is_not_remembered() -> None:
    assert is_sensitive("My netbanking login is ravi and Sunshine99")


def test_eva_can_read_nearly_all_of_her_own_code() -> None:
    """A stand-in for ordinary projects: what is redacted here is redacted in theirs."""
    files = list((Path(__file__).parents[2] / "src").rglob("*.py"))
    flagged = [f.name for f in files if find_secrets(f.read_text(encoding="utf-8"), source=True)]
    assert len(files) > 100 and len(flagged) <= 5, flagged


@pytest.mark.parametrize(
    "text",
    [
        "credentials: correct-horse-battery",
        "passwords: 48151623",
        "db.credentials=sunflowerfield",
        "my credentials: correct-horse-battery",
        "wifi passwords: sunflowerfield",
    ],
)
def test_a_plural_name_hides_no_secret(text: str) -> None:
    clean, count = redact(text)
    assert count == 1 and text.split("=")[-1].split(": ")[-1] not in clean


@pytest.mark.parametrize(
    "code",
    [
        "  password VARCHAR(255) NOT NULL",
        "password = Column(String(255))",
        "token = secrets.token_hex(16)",
        "token = generate_token(length=32)",
        "tokens = tokenizer.encode(text)",
        "# password = getpass.getpass()",
    ],
)
def test_a_number_in_a_call_is_no_secret(code: str) -> None:
    assert redact(code, source=True) == (code, 0)


@pytest.mark.parametrize(
    "code",
    [
        "# db password: supersecret",
        "// password = supersecret",
        'password = os.getenv("PW", "supersecret")',
        'password = os.environ.get("PW", "supersecret")',
    ],
)
def test_a_secret_in_a_comment_or_as_a_fallback(code: str) -> None:
    clean, count = redact(code, source=True)
    assert count == 1 and "supersecret" not in clean


def test_a_password_with_a_bracket_is_found_where_values_have_no_quotes() -> None:
    assert redact("password: MyCat(2019)")[1] == 1  # a settings file, or a message
