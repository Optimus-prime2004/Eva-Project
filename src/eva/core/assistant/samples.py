"""Fixed help text and a handful of sample phrases. Synthetic demo data, not a translator."""

from __future__ import annotations

import unicodedata

DEMO_LABEL = "Sample translation (demo data, not a translator)"

HELP_INTRO = "Here is what I can do in this build:"
# (command, what to know about it): the desktop shows these as a list, other clients as text.
HELP_COMMANDS: tuple[tuple[str, str], ...] = (
    ("remind me to call the bank at 5 pm", ""),
    ("remind me to stretch in 10 minutes", ""),
    ("remind me to water plants tomorrow at 9 am", ""),
    ("add milk to my to-do list", "kept only if you press Save"),
    ("what do I have today", ""),
    ("start a focus timer for 25 minutes", ""),
    ("open calculator", "opens after you approve it"),
    ('translate "good morning" to tamil', "sample phrases; more with local AI on"),
    ("pause everything", "cancels pending requests and blocks new ones"),
    ("stop", "cancels what is waiting for approval"),
    ("help", ""),
)
HELP_CLOSING = (
    "Reminders, programs and file changes open an approval window. Nothing happens unless you "
    "press Approve there."
)
HELP_TEXT = "\n\n".join(
    (
        HELP_INTRO,
        "\n".join(f"{command}   ({note})" if note else command for command, note in HELP_COMMANDS),
        HELP_CLOSING,
    )
)

# English -> Tamil sample pairs. The reverse direction is derived from the same table.
_EN_TA: dict[str, str] = {
    "hello": "வணக்கம்",
    "good morning": "காலை வணக்கம்",
    "thank you": "நன்றி",
    "how are you": "எப்படி இருக்கிறீர்கள்?",
    "good night": "இனிய இரவு",
}

SAMPLE_PHRASES = tuple(_EN_TA)

_STRIP = " \t\"'“”‘’.!?"


def _key(phrase: str) -> str:
    return unicodedata.normalize("NFC", " ".join(phrase.split())).strip(_STRIP).casefold()


_TO_TAMIL = {_key(en): ta for en, ta in _EN_TA.items()}
_TO_ENGLISH = {_key(ta): en[0].upper() + en[1:] + ("?" if ta.endswith("?") else "")
               for en, ta in _EN_TA.items()}  # fmt: skip


def sample_translation(phrase: str, target: str) -> str | None:
    """Look up a sample phrase. target is "tamil" or "english". None if it isn't a sample."""
    table = _TO_TAMIL if target == "tamil" else _TO_ENGLISH
    return table.get(_key(phrase))


def unknown_phrase_reply() -> str:
    listed = ", ".join(SAMPLE_PHRASES)
    return f"I only have a few sample phrases in this build: {listed}. Try one of those."
