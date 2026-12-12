from __future__ import annotations

import pytest

from resume_lens.job.title import extract_title


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Senior Python Developer\nWe are hiring.", "Senior Python Developer"),
        (
            "We are a large company hiring many people across many regions and teams today\n"
            "Job title: Data Analyst",
            "Data Analyst",
        ),
        ("ROLE: Nurse", "Nurse"),
        ("Position:  Site Supervisor ", "Site Supervisor"),
        ("The role: Nurse", "The role: Nurse"),
        ("We are hiring a nurse.", None),
        (
            "One two three four five six seven eight nine ten",
            "One two three four five six seven eight nine ten",
        ),
        ("One two three four five six seven eight nine ten eleven", None),
        ("Requirements\nPython", None),
        ("Job title:\nNurse", None),
        ("\n\n  Nurse  \nx", "Nurse"),
        ("• Nurse", "Nurse"),
        ("", None),
    ],
)
def test_title_rule(text: str, expected: str | None) -> None:
    assert extract_title(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [("Developer, C#", "Developer, C#"), ("* C#", "C#")],
)
def test_trailing_hash_survives_in_titles(text: str, expected: str) -> None:
    assert extract_title(text) == expected


def test_labelled_line_later_in_the_text_is_found_after_prose() -> None:
    text = "This is a long opening sentence that describes the company in some detail.\nRole: Chef"
    assert extract_title(text) == "Chef"
