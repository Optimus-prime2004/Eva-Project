"""Reading "send Ravi a message": who it is for and what it says, both only as they were said."""

from __future__ import annotations

from dataclasses import replace

import pytest

from eva.core.assistant.sending import Send, sending


@pytest.mark.parametrize(
    ("said", "how", "who", "words"),
    [
        ("send a WhatsApp message to Ravi saying I'll be late", "whatsapp", "Ravi", "I'll be late"),
        ("Eva, can you message Asha Kumar: the parcel is here", "message", "Asha Kumar", "the parcel is here"),
        ("whatsapp amma that I reached home", "whatsapp", "amma", "I reached home"),
        ("send Ravi a whatsapp message", "whatsapp", "Ravi", ""),
        ("text my brother that dinner is ready", "message", "my brother", "dinner is ready"),
        ("Ravi ku whatsapp la late aagum nu message anuppu", "whatsapp", "Ravi", "late aagum"),
        ("Asha ku naan vandhuten nu message pannu", "message", "Asha", "naan vandhuten"),
        ("amma ku whatsapp pannu", "whatsapp", "amma", ""),
        ("ரவிக்கு நான் வர லேட் ஆகும்னு வாட்ஸ்அப் பண்ணு", "whatsapp", "ரவி", "நான் வர லேட் ஆகும்"),
        ("அம்மாவுக்கு வந்துட்டேன் என்று செய்தி அனுப்பு", "message", "அம்மா", "வந்துட்டேன்"),
        ("அம்மாவுக்கு செய்தி அனுப்பு", "message", "அம்மா", ""),
        ("email Asha about the invoice", "email", "Asha", "the invoice"),
        ("write an email to asha@example.com about the meeting on Monday", "email", "asha@example.com", "the meeting on Monday"),
        ("Asha ku invoice pathi email anuppu", "email", "Asha", "invoice"),
        ("call amma", "call", "amma", ""),
        ("video call Ravi on whatsapp", "call", "Ravi", ""),
        ("Suresh ku phone pannu", "call", "Suresh", ""),
    ],
)  # fmt: skip
def test_who_and_what(said, how, who, words):
    found = sending(said)
    assert found is not None
    assert replace(found, only_if_known=False) == Send(how, who, words)
    assert found.only_if_known is (how == "call" or f"{who}:" in said)


@pytest.mark.parametrize(
    "said",
    [
        "how do I send a message in WhatsApp?",
        "what is an email address",
        "write a polite email about leave",
        "open whatsapp",
        "whatsapp",
        "remind me to message Ravi at 5 pm",
        "add email the invoice to my tasks",
        "write a function to send an email",
        "message queue explained",
        "call the function twice",
        "naalaiku 5 manikku Ravi ku call panna remind pannu",
    ],
)
def test_talk_about_messages_sends_none(said):
    assert sending(said) is None
