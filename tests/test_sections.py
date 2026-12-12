"""Hand-built Line tests for sections.split_sections (story 3). No files are read."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from resume_lens import rules
from resume_lens.model import LayoutResult, Line, Section
from resume_lens.report.build import build_resume_report
from resume_lens.sections import split_sections


def _line(index: int, text: str, marker: str | None = None) -> Line:
    return Line(index=index, text=text, page=1, marker=marker)


def _lines(*texts: str) -> tuple[Line, ...]:
    return tuple(_line(i, text) for i, text in enumerate(texts))


def _kinds_data() -> dict[str, list[str]]:
    kinds: dict[str, list[str]] = rules.load_rules()["sections"]["kinds"]
    return kinds


def _phrases() -> list[tuple[str, str]]:
    return [(kind, phrase) for kind, phrases in _kinds_data().items() for phrase in phrases]


def _assert_partition(lines: tuple[Line, ...], sections: tuple[Section, ...]) -> None:
    assert sections, "non-empty input gives at least one section"
    assert sections[0].start == lines[0].index
    for previous, current in zip(sections, sections[1:], strict=False):
        assert current.start == previous.end
    assert sections[-1].end == lines[-1].index + 1
    covered = [i for s in sections for i in range(s.start, s.end)]
    assert covered == [line.index for line in lines]


def _only_heading(text: str, marker: str | None = None) -> Section:
    """Split a document with a plain line, then the candidate heading, then a body line."""
    lines = (_line(0, "Jane Example"), _line(1, text, marker), _line(2, "Body text."))
    sections = split_sections(lines)
    assert len(sections) == 2
    return sections[1]


def test_empty_input_gives_no_sections() -> None:
    assert split_sections(()) == ()


def test_single_plain_line_is_a_header() -> None:
    sections = split_sections((_line(0, "Jane Example"),))
    assert sections == (
        Section(kind="header", heading_line=None, heading_text=None, start=0, end=1),
    )


def test_first_line_heading_has_no_header() -> None:
    lines = _lines("Summary", "I build things.", "Experience", "Engineer at Acme.")
    sections = split_sections(lines)
    assert [s.kind for s in sections] == ["summary", "experience"]
    assert sections[0].start == 0


def test_heading_on_last_line_is_a_one_line_section() -> None:
    lines = _lines("Jane", "Body.", "Skills")
    sections = split_sections(lines)
    assert sections[-1] == Section(
        kind="skills", heading_line=2, heading_text="Skills", start=2, end=3
    )
    _assert_partition(lines, sections)


@pytest.mark.parametrize(
    "texts",
    [
        ("Jane", "Summary", "Experience", "Education", "Skills"),
        ("Jane", "Body", "Summary", "Summary", "Body", "Experience", "Experience"),
        ("Jane", "Summary", "Body", "Body", "Body", "Experience"),
        ("Summary", "Body", "Skills"),
        ("Jane",),
        ("Jane", "Body", "Body"),
    ],
)
def test_partition_covers_every_line_once(texts: tuple[str, ...]) -> None:
    lines = _lines(*texts)
    _assert_partition(lines, split_sections(lines))


def test_repeated_kinds_stay_separate_sections() -> None:
    lines = _lines("Jane", "Experience", "Acme", "Experience", "Beta")
    sections = split_sections(lines)
    assert [s.kind for s in sections] == ["header", "experience", "experience"]
    assert sections[1].heading_line == 1
    assert sections[2].heading_line == 3


@pytest.mark.parametrize(("kind", "phrase"), _phrases(), ids=lambda v: str(v))
def test_every_phrase_in_data_is_recognised(kind: str, phrase: str) -> None:
    section = _only_heading(phrase.title())
    assert section.kind == kind
    assert section.heading_line == 1
    assert section.heading_text == phrase.title()


@pytest.mark.parametrize(
    "text", ["EXPERIENCE", "experience", "Experience:", "- Experience -", "  Experience  "]
)
def test_case_and_surrounding_punctuation(text: str) -> None:
    section = _only_heading(text)
    assert section.kind == "experience"
    assert section.heading_text == text


def test_sentence_stop_is_not_a_heading() -> None:
    lines = _lines("Jane", "Experience.", "Experience with Python.", "Body.")
    sections = split_sections(lines)
    assert [s.kind for s in sections] == ["header"]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Skills & Awards", "skills"),
        ("Skills and Awards", "skills"),
        ("Education / Training", "education"),
        ("Education and Training", "education"),
        ("Awards, Languages", "other"),
    ],
)
def test_joined_headings_take_the_kind_of_the_first_phrase(text: str, kind: str) -> None:
    section = _only_heading(text)
    assert section.kind == kind
    assert section.heading_text == text


@pytest.mark.parametrize(
    "text",
    ["Skills & Hobbies & Interests & Awards", "Skills & Dogs"],
)
def test_too_many_or_unknown_joined_parts_are_not_headings(text: str) -> None:
    lines = _lines("Jane", text, "Body.")
    assert [s.kind for s in split_sections(lines)] == ["header"]


@pytest.mark.parametrize(
    "text",
    [
        "Skills: IV therapy, Triage",
        "Summary of the quarter and next steps for the team",
        "Misc",
        "",
        "   ",
    ],
)
def test_non_headings_stay_in_the_header(text: str) -> None:
    lines = _lines("Jane", text, "Body.")
    sections = split_sections(lines)
    assert [s.kind for s in sections] == ["header"]
    _assert_partition(lines, sections)


def test_bullet_marked_phrase_is_not_a_heading() -> None:
    lines = (_line(0, "Jane"), _line(1, "Summary", marker="•"), _line(2, "Body."))
    assert [s.kind for s in split_sections(lines)] == ["header"]


def test_languages_is_other_and_unknown_wording_is_never_other() -> None:
    assert _only_heading("Languages").kind == "other"
    lines = _lines("Jane", "Misc", "Body.")
    sections = split_sections(lines)
    assert [s.kind for s in sections] == ["header"]
    assert all(s.kind != "other" for s in sections)


def test_offsets_follow_line_index() -> None:
    lines = (
        Line(index=10, text="Jane", page=1),
        Line(index=11, text="Summary", page=1),
        Line(index=12, text="Body.", page=1),
        Line(index=13, text="Experience", page=1),
        Line(index=14, text="Acme.", page=1),
    )
    sections = split_sections(lines)
    assert sections == (
        Section(kind="header", heading_line=None, heading_text=None, start=10, end=11),
        Section(kind="summary", heading_line=11, heading_text="Summary", start=11, end=13),
        Section(kind="experience", heading_line=13, heading_text="Experience", start=13, end=15),
    )


def test_rules_are_read_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    lines = _lines("Jane", "My Story", "Body.")
    assert [s.kind for s in split_sections(lines)] == ["header"]

    data = copy.deepcopy(rules.load_rules())
    data["sections"]["kinds"]["summary"].append("my story")
    monkeypatch.setattr(rules, "load_rules", lambda: data)
    assert [s.kind for s in split_sections(lines)] == ["header", "summary"]


def test_max_heading_words_is_read_from_data(monkeypatch: pytest.MonkeyPatch) -> None:
    lines = _lines("Jane", "Education and Training", "Body.")
    assert [s.kind for s in split_sections(lines)] == ["header", "education"]

    data: dict[str, Any] = copy.deepcopy(rules.load_rules())
    data["sections"]["max_heading_words"] = 1
    monkeypatch.setattr(rules, "load_rules", lambda: data)
    assert [s.kind for s in split_sections(lines)] == ["header"]


def test_split_is_deterministic() -> None:
    lines = _lines("Jane", "Summary", "Body.", "Skills & Awards", "Item")
    assert split_sections(lines) == split_sections(lines)


def test_report_maps_sections_one_to_one() -> None:
    lines = _lines("Jane", "Summary", "Body.", "Experience", "Acme.")
    sections = split_sections(lines)
    report = build_resume_report("ok", layout=LayoutResult(lines), sections=sections)
    mapped = [(s.kind, s.heading, s.start, s.end) for s in report.sections]
    assert mapped == [
        ("header", None, 0, 1),
        ("summary", "Summary", 1, 3),
        ("experience", "Experience", 3, 5),
    ]
