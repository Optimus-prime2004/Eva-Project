"""Requests to find a file, and which files fit one."""

from __future__ import annotations

import pytest

from eva.core.assistant.finding import Find, finding, matching


@pytest.mark.parametrize(
    ("said", "wanted"),
    [
        ("find prices.py", Find("prices.py")),
        ("where is prices.py?", Find("prices.py")),
        ("open the report march.docx", Find("report march.docx")),
        ("prices.py enga irukku", Find("prices.py")),
        ("prices.py thedu", Find("prices.py")),
        ("prices.py எங்கே இருக்கு?", Find("prices.py")),
        ("search for total in my files", Find(inside="total")),
        ('find "unit price" in the files', Find(inside="unit price")),
        ("find the latest pdf", Find(kinds=(".pdf",), newest=True)),
        (
            "Ennoda reports folder la latest PDF ah kaattu",
            Find(kinds=(".pdf",), newest=True, folder="reports"),
        ),
        (
            "என்னோட reports folder ல கடைசி pdf காட்டு",
            Find(kinds=(".pdf",), newest=True, folder="reports"),
        ),
        (
            "show me the newest file in my college notes folder",
            Find(newest=True, folder="college notes"),
        ),
    ],
)
def test_requests_that_name_a_file_are_understood(said: str, wanted: Find) -> None:
    assert finding(said) == wanted


@pytest.mark.parametrize(
    "said",
    ["find my keys", "where is Chennai?", "open calculator", "what is node.js?", "find peace",
     "explain prices.py", "where is example.com hosted",
     "what is the last word in this file?", "find the latest text in the document"],
)  # fmt: skip
def test_other_talk_is_not_a_search(said: str) -> None:
    assert finding(said) is None


def test_the_best_name_comes_first_and_then_the_newest() -> None:
    files = [("old/report.txt", 1.0), ("report/notes.txt", 9.0), ("new/report.txt", 5.0)]
    assert matching(files, Find("report")) == [
        "new/report.txt",
        "old/report.txt",
        "report/notes.txt",
    ]
    assert matching(files, Find("report", kinds=(".pdf",))) == []
