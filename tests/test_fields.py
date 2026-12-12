"""Field extraction: contact, positions, bullets, education, dates and totals (AD-16, AD-19).

Lines and sections are hand-built here; `split_sections` is not called. Expected values are
written by hand from the text given in each test.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from resume_lens import rules
from resume_lens.fields import dates, extract_fields
from resume_lens.fields.dates import find_range
from resume_lens.layout import layout
from resume_lens.model import (
    STATUS_OK,
    Contact,
    Education,
    FieldsResult,
    Line,
    Position,
    Section,
)
from resume_lens.read import read
from resume_lens.sections import split_sections
from tests.accuracy.harness import load_expected
from tests.conftest import expected_path, resume_fixture_files

FIXTURES = Path(__file__).parent / "fixtures" / "resumes"


def _line(index: int, text: str, marker: str | None = None) -> Line:
    return Line(index=index, text=text, page=1, marker=marker)


def _lines(*texts: str | tuple[str, str]) -> tuple[Line, ...]:
    """Plain texts get no marker; a (marker, text) tuple gets one."""
    built: list[Line] = []
    for index, item in enumerate(texts):
        if isinstance(item, tuple):
            built.append(_line(index, item[1], item[0]))
        else:
            built.append(_line(index, item))
    return tuple(built)


def _section(kind: str, heading: int | None, start: int, end: int) -> Section:
    return Section(
        kind=kind,
        heading_line=heading,
        heading_text=None if heading is None else kind.title(),
        start=start,
        end=end,
    )


def _position(
    start: str | None,
    end: str | None,
    current: bool = False,
    title: str | None = None,
) -> Position:
    duration = dates.duration_months(start, end, current)
    return Position(
        title=title,
        company=None,
        start=start,
        end=end,
        current=current,
        duration_months=duration,
    )


# --- dates -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "start", "end", "current"),
    [
        ("Apr 2021 - Present", "2021-04", None, True),
        ("April 2021 – Mar 2022", "2021-04", "2022-03", False),
        ("04/2021 - 03/2022", "2021-04", "2022-03", False),
        ("2021-04 to 2022-03", "2021-04", "2022-03", False),
        ("2019 - 2021", "2019", "2021", False),
        ("Sept 2018 - Now", "2018-09", None, True),
        ("2019-2021", "2019", "2021", False),
        ("APR 2021 - PRESENT", "2021-04", None, True),
    ],
)
def test_date_range_is_found(text: str, start: str, end: str | None, current: bool) -> None:
    found = find_range(text)
    assert found is not None
    assert (found.start, found.end, found.current) == (start, end, current)
    assert found.span_start == 0
    assert found.span_end == len(text)


@pytest.mark.parametrize("text", ["2021", "Present - 2020", "Engineer at Acme"])
def test_text_without_a_range_has_none(text: str) -> None:
    assert find_range(text) is None


def test_duration_is_inclusive_months() -> None:
    assert dates.duration_months("2020-01", "2020-03", False) == 3


def test_duration_of_the_same_month_is_one() -> None:
    assert dates.duration_months("2020-05", "2020-05", False) == 1


@pytest.mark.parametrize(
    ("start", "end", "current"),
    [
        ("2019", "2021", False),
        ("2019-01", "2021", False),
        ("2019-01", "2021-03", True),
        (None, "2021-03", False),
        ("2019-01", None, False),
        ("2021-03", "2019-01", False),
    ],
)
def test_duration_is_none_when_not_computable(
    start: str | None, end: str | None, current: bool
) -> None:
    assert dates.duration_months(start, end, current) is None


def test_total_counts_one_closed_range() -> None:
    assert dates.total_experience_months([_position("2020-01", "2020-03")]) == 3


def test_total_counts_overlap_once() -> None:
    positions = [_position("2018-01", "2019-12"), _position("2019-06", "2020-06")]
    assert dates.total_experience_months(positions) == 30


def test_total_counts_a_range_inside_another_once() -> None:
    positions = [_position("2018-01", "2020-12"), _position("2019-03", "2019-04")]
    assert dates.total_experience_months(positions) == 36


def test_total_counts_adjacent_ranges_fully() -> None:
    positions = [_position("2020-01", "2020-03"), _position("2020-04", "2020-06")]
    assert dates.total_experience_months(positions) == 6


def test_total_ignores_year_only_and_current_positions() -> None:
    positions = [
        _position("2020-01", "2020-03"),
        _position("2015", "2018"),
        _position("2021-06", None, current=True),
    ]
    assert dates.total_experience_months(positions) == 3


def test_total_is_none_when_only_year_precision_ranges() -> None:
    assert dates.total_experience_months([_position("2017", "2021")]) is None


def test_total_is_none_for_no_positions() -> None:
    assert dates.total_experience_months([]) is None


def test_open_ended_since_is_the_earliest_current_start() -> None:
    positions = [_position("2021-06", None, current=True), _position("2019-03", None, True)]
    assert dates.open_ended_since(positions) == "2019-03"


def test_open_ended_since_keeps_a_year_only_start_as_parsed() -> None:
    positions = [_position("2019-03", None, current=True), _position("2019", None, current=True)]
    assert dates.open_ended_since(positions) == "2019"


def test_open_ended_since_is_none_without_current_positions() -> None:
    assert dates.open_ended_since([_position("2019-03", "2020-01")]) is None


def test_open_ended_since_skips_a_current_position_without_a_start() -> None:
    positions = [_position(None, None, current=True), _position("2020-02", None, current=True)]
    assert dates.open_ended_since(positions) == "2020-02"


# --- contact -------------------------------------------------------------------------------


def _header(*texts: str) -> tuple[tuple[Line, ...], tuple[Section, ...]]:
    lines = _lines(*texts)
    return lines, (_section("header", None, 0, len(lines)),)


def test_empty_input_gives_an_empty_result() -> None:
    assert extract_fields((), ()) == FieldsResult(
        Contact(None, None, None, None, ()), (), (), None, None
    )


def test_lines_without_sections_give_an_empty_contact() -> None:
    result = extract_fields(_lines("Jane Doe", "jane@x.org"), ())
    assert result.contact == Contact(None, None, None, None, ())


def test_nursing_header_lines_give_the_contact() -> None:
    lines, sections = _header(
        "Jordan Example",
        "jordan.example@example.com | 555-0100 | linkedin.com/in/jordan-example | Riverton",
    )
    contact = extract_fields(lines, sections).contact
    assert contact == Contact(
        name="Jordan Example",
        email="jordan.example@example.com",
        phone="555-0100",
        location="Riverton",
        links=("linkedin.com/in/jordan-example",),
    )


def test_international_phone_and_https_link_and_city_region() -> None:
    lines, sections = _header(
        "Jane Doe",
        "jane@x.org | +1 (415) 555-0134 | https://www.janedoe.dev | Austin, TX",
    )
    contact = extract_fields(lines, sections).contact
    assert contact is not None
    assert contact.phone == "+1 (415) 555-0134"
    assert contact.links == ("https://www.janedoe.dev",)
    assert contact.location == "Austin, TX"


def test_a_year_range_in_the_header_is_not_a_phone() -> None:
    lines, sections = _header("Jane Doe", "2019 - 2021")
    contact = extract_fields(lines, sections).contact
    assert contact is not None
    assert contact.phone is None


def test_location_label_gives_the_location() -> None:
    lines, sections = _header("Jane Doe", "jane@x.org", "Location: Lisbon")
    contact = extract_fields(lines, sections).contact
    assert contact is not None
    assert contact.location == "Lisbon"


def test_email_and_link_only_header_has_no_name() -> None:
    lines, sections = _header("jane@x.org | https://janedoe.dev")
    contact = extract_fields(lines, sections).contact
    assert contact is not None
    assert contact.name is None
    assert contact.email == "jane@x.org"
    assert contact.links == ("https://janedoe.dev",)


def test_header_without_a_name_line_gives_name_none() -> None:
    lines, sections = _header("jane@x.org | 555-0134")
    contact = extract_fields(lines, sections).contact
    assert contact is not None
    assert contact.name is None
    assert contact.phone == "555-0134"


def test_a_contact_line_before_the_name_still_finds_the_name() -> None:
    lines, sections = _header("jane@x.org | 555-0134", "Jane Doe")
    contact = extract_fields(lines, sections).contact
    assert contact is not None
    assert contact.name == "Jane Doe"
    assert contact.email == "jane@x.org"


def test_lines_beyond_scan_lines_are_not_searched() -> None:
    scan_lines = int(rules.load_rules()["fields"]["contact"]["scan_lines"])
    texts = ["Note: see below."] * scan_lines + ["Jane Doe"]
    lines, sections = _header(*texts)
    contact = extract_fields(lines, sections).contact
    assert contact is not None
    assert contact.name is None


def test_resume_title_line_is_never_a_name() -> None:
    lines, sections = _header("Resume", "Jane Doe")
    contact = extract_fields(lines, sections).contact
    assert contact is not None
    assert contact.name == "Jane Doe"


def test_no_header_section_gives_an_empty_contact() -> None:
    lines = _lines("Jane Doe", "jane@x.org")
    sections = (_section("summary", None, 0, 2),)
    assert extract_fields(lines, sections).contact == Contact(None, None, None, None, ())


def test_contact_block_after_a_summary_heading_is_found() -> None:
    lines = _lines(
        "Jane Doe",
        "Summary",
        "Short intro about the candidate.",
        "jane@x.org | 555-0134 | https://janedoe.dev",
    )
    sections = (
        _section("header", None, 0, 1),
        _section("summary", 1, 1, 4),
    )
    contact = extract_fields(lines, sections).contact
    assert contact == Contact(
        name="Jane Doe",
        email="jane@x.org",
        phone="555-0134",
        location=None,
        links=("https://janedoe.dev",),
    )


def test_name_is_taken_only_from_the_header_when_contact_is_found_after_a_heading() -> None:
    lines = _lines("Note", "Priya Shah", "priya@x.org | 555-0199")
    sections = (
        _section("header", None, 0, 1),
        _section("summary", 1, 1, 3),
    )
    contact = extract_fields(lines, sections).contact
    assert contact is not None
    assert contact.name is None
    assert contact.email == "priya@x.org"
    assert contact.phone == "555-0199"


def test_header_contact_is_kept_and_the_body_does_not_override_it() -> None:
    lines = _lines(
        "Jane Doe",
        "jane@x.org | 555-0134",
        "Summary",
        "other@x.org | 555-0000",
    )
    sections = (
        _section("header", None, 0, 2),
        _section("summary", 2, 2, 4),
    )
    contact = extract_fields(lines, sections).contact
    assert contact is not None
    assert contact.email == "jane@x.org"
    assert contact.phone == "555-0134"


# --- positions -----------------------------------------------------------------------------


def _experience(*texts: str | tuple[str, str]) -> tuple[tuple[Line, ...], tuple[Section, ...]]:
    lines = _lines(*texts)
    return lines, (_section("experience", None, 0, len(lines)),)


def _positions(*texts: str | tuple[str, str]) -> tuple[Position, ...]:
    lines, sections = _experience(*texts)
    return extract_fields(lines, sections).positions


def test_title_then_company_for_a_dash_head() -> None:
    (position,) = _positions("Registered Nurse - Lakeside Medical Center", "Apr 2021 - Present")
    assert (position.title, position.company) == ("Registered Nurse", "Lakeside Medical Center")
    assert (position.start, position.end, position.current) == ("2021-04", None, True)
    assert position.duration_months is None


def test_company_then_title_for_a_dash_head() -> None:
    (position,) = _positions(
        "Quillstone Labs - Software Engineer", "Jun 2021 - Present | Lakeshore"
    )
    assert (position.title, position.company) == ("Software Engineer", "Quillstone Labs")
    assert (position.start, position.current) == ("2021-06", True)


def test_at_separator_splits_title_and_company() -> None:
    (position,) = _positions("Software Engineer at Acme Corp", "2019 - 2021")
    assert (position.title, position.company) == ("Software Engineer", "Acme Corp")
    assert (position.start, position.end, position.duration_months) == ("2019", "2021", None)


def test_pipe_separator_with_company_first() -> None:
    (position,) = _positions("Acme Corp | Software Engineer", "2019 - 2021")
    assert (position.title, position.company) == ("Software Engineer", "Acme Corp")


def test_undecided_pair_takes_the_document_majority() -> None:
    positions = _positions(
        "Registered Nurse - Lakeside Medical Center",
        "Apr 2021 - Present",
        "Alpha - Beta",
        "2019 - 2020",
    )
    assert (positions[1].title, positions[1].company) == ("Alpha", "Beta")


def test_undecided_pair_with_no_decided_header_uses_default_order() -> None:
    (position,) = _positions("Alpha - Beta", "2019 - 2020")
    assert (position.title, position.company) == ("Alpha", "Beta")


def test_single_part_with_a_title_word_is_a_title() -> None:
    (position,) = _positions("Registered Nurse", "2019 - 2020")
    assert (position.title, position.company) == ("Registered Nurse", None)


def test_single_part_with_a_company_word_is_a_company() -> None:
    (position,) = _positions("Lakeside Medical Center", "2019 - 2020")
    assert (position.title, position.company) == (None, "Lakeside Medical Center")


def test_date_only_line_gives_a_position_without_title_or_company() -> None:
    (position,) = _positions("2019 - 2021", ("•", "Shipped the release"))
    assert (position.title, position.company) == (None, None)
    assert [bullet.text for bullet in position.bullets] == ["Shipped the release"]


def test_range_on_the_head_line_with_a_location_line_after() -> None:
    positions = _positions(
        "Registered Nurse - Lakeside Medical Center Apr 2021 - Present",
        "Riverton",
        ("•", "Assess patients"),
    )
    assert len(positions) == 1
    assert (positions[0].title, positions[0].company) == (
        "Registered Nurse",
        "Lakeside Medical Center",
    )
    assert [bullet.text for bullet in positions[0].bullets] == ["Assess patients"]


def test_two_positions_in_one_section_keep_document_order() -> None:
    positions = _positions(
        "Registered Nurse - Lakeside Medical Center",
        "Apr 2021 - Present",
        "Staff Nurse - Harbor Community Hospital",
        "Jan 2019 - Mar 2021",
    )
    assert [p.title for p in positions] == ["Registered Nurse", "Staff Nurse"]
    assert [p.duration_months for p in positions] == [None, 27]


def test_a_position_without_marker_lines_has_no_bullets() -> None:
    (position,) = _positions("Registered Nurse - Lakeside Medical Center", "Apr 2021 - Present")
    assert position.bullets == ()


def test_an_experience_section_without_a_date_range_gives_no_positions() -> None:
    assert _positions("Registered Nurse - Lakeside Medical Center", "Did things") == ()


def test_bullets_before_the_first_header_are_ignored() -> None:
    positions = _positions(
        ("•", "Orphan bullet"),
        "Registered Nurse - Lakeside Medical Center",
        "Apr 2021 - Present",
        ("•", "Real bullet"),
    )
    assert [bullet.text for bullet in positions[0].bullets] == ["Real bullet"]


def test_two_experience_sections_give_positions_in_order() -> None:
    lines = _lines(
        "Registered Nurse - Lakeside Medical Center",
        "Apr 2021 - Present",
        "Staff Nurse - Harbor Community Hospital",
        "Jan 2019 - Mar 2021",
    )
    sections = (
        _section("experience", None, 0, 2),
        _section("experience", None, 2, 4),
    )
    result = extract_fields(lines, sections)
    assert [p.title for p in result.positions] == ["Registered Nurse", "Staff Nurse"]


def test_a_non_experience_section_is_not_read_for_positions() -> None:
    lines = _lines("Registered Nurse - Lakeside Medical Center", "Apr 2021 - Present")
    sections = (_section("summary", None, 0, 2),)
    assert extract_fields(lines, sections).positions == ()


# --- bullets and skill lines ------------------------------------------------------------------


def test_bullet_id_is_the_first_line_index() -> None:
    positions = _positions(
        "Registered Nurse - Lakeside Medical Center",
        "Apr 2021 - Present",
        ("•", "Assess patients"),
    )
    (bullet,) = positions[0].bullets
    assert (bullet.bullet_id, bullet.lines) == (2, (2,))


def test_a_wrapped_bullet_is_one_bullet_with_all_its_lines() -> None:
    positions = _positions(
        "Registered Nurse - Lakeside Medical Center",
        "Apr 2021 - Present",
        ("•", "Assess the patients"),
        "and escalate changes",
        "early.",
    )
    (bullet,) = positions[0].bullets
    assert bullet.bullet_id == 2
    assert bullet.lines == (2, 3, 4)
    assert bullet.text == "Assess the patients and escalate changes early."


def test_the_next_header_is_not_swallowed_by_the_previous_bullet() -> None:
    positions = _positions(
        "Registered Nurse - Lakeside Medical Center",
        "Apr 2021 - Present",
        ("•", "Assess patients"),
        "Quillstone Labs - Software Engineer",
        "Jun 2021 - Present",
    )
    assert len(positions) == 2
    assert [b.text for b in positions[0].bullets] == ["Assess patients"]
    assert positions[1].bullets == ()


def test_skill_lines_are_not_bullets_with_or_without_a_marker() -> None:
    positions = _positions(
        "Registered Nurse - Lakeside Medical Center",
        "Apr 2021 - Present",
        "Stack: Python, SQL",
        ("•", "Tools: Excel"),
    )
    assert positions[0].bullets == ()
    assert positions[0].skill_lines == (2, 3)


def test_a_marker_less_line_after_a_skill_line_joins_the_skill_lines() -> None:
    positions = _positions(
        "Registered Nurse - Lakeside Medical Center",
        "Apr 2021 - Present",
        "Stack: Python, SQL",
        "Docker and Git",
    )
    assert positions[0].skill_lines == (2, 3)
    assert positions[0].bullets == ()


def test_line_indexes_follow_the_line_index_not_the_position() -> None:
    lines = tuple(
        Line(index=10 + offset, text=text, page=1, marker=marker)
        for offset, (text, marker) in enumerate(
            [
                ("Registered Nurse - Lakeside Medical Center", None),
                ("Apr 2021 - Present", None),
                ("Assess patients", "•"),
                ("and escalate", None),
            ]
        )
    )
    sections = (_section("experience", None, 10, 14),)
    (position,) = extract_fields(lines, sections).positions
    (bullet,) = position.bullets
    assert (bullet.bullet_id, bullet.lines) == (12, (12, 13))


# --- education ----------------------------------------------------------------------------------


def _education(*texts: str | tuple[str, str]) -> tuple[Education, ...]:
    lines = _lines(*texts)
    return extract_fields(lines, (_section("education", None, 0, len(lines)),)).education


def test_degree_line_then_institution_with_dates() -> None:
    (entry,) = _education(
        "Bachelor of Science in Nursing",
        "Northfield State College | 2011 - 2015",
    )
    assert entry == Education(
        degree="Bachelor of Science",
        field="Nursing",
        institution="Northfield State College",
        start="2011",
        end="2015",
    )


def test_degree_with_dates_then_institution() -> None:
    (entry,) = _education("Bachelor of Science 2011 - 2015", "Northfield State College")
    assert (entry.degree, entry.institution, entry.start, entry.end) == (
        "Bachelor of Science",
        "Northfield State College",
        "2011",
        "2015",
    )


def test_institution_first_then_degree() -> None:
    (entry,) = _education("Northfield State College | 2011 - 2015", "Bachelor of Science")
    assert (entry.degree, entry.institution, entry.start, entry.end) == (
        "Bachelor of Science",
        "Northfield State College",
        "2011",
        "2015",
    )


def test_two_entries_are_split_at_the_second_degree() -> None:
    entries = _education(
        "BSc",
        "Uni X University | 2010 - 2014",
        "MSc",
        "Uni Y University | 2014 - 2016",
    )
    assert [(e.degree, e.institution, e.start, e.end) for e in entries] == [
        ("BSc", "Uni X University", "2010", "2014"),
        ("MSc", "Uni Y University", "2014", "2016"),
    ]


def test_parenthesised_field_is_split_from_the_degree() -> None:
    (entry,) = _education(
        "Bachelor of Business Administration (Accounting)",
        "Westbrook University | 2013 - 2017",
    )
    assert (entry.degree, entry.field) == ("Bachelor of Business Administration", "Accounting")


def test_degree_without_a_field_keeps_the_whole_degree() -> None:
    (entry,) = _education("Bachelor of Arts", "Harborview State University")
    assert (entry.degree, entry.field) == ("Bachelor of Arts", None)


def test_a_single_year_is_the_end() -> None:
    (entry,) = _education("Lakeshore Institute of Technology | 2015")
    assert (entry.start, entry.end) == (None, "2015")


def test_gpa_line_is_ignored() -> None:
    (entry,) = _education(
        "Bachelor of Science in Nursing",
        "Northfield State College | 2011 - 2015",
        "GPA: 3.9",
    )
    assert entry.end == "2015"


def test_a_line_with_a_marker_is_ignored() -> None:
    assert _education(("•", "Bachelor of Arts")) == ()


def test_an_entry_with_neither_degree_nor_institution_is_dropped() -> None:
    assert _education("Coursework and projects 2014 - 2015") == ()


# --- rules are data ------------------------------------------------------------------------------


def _patched_rules(
    monkeypatch: pytest.MonkeyPatch, change: Callable[[dict[str, Any]], None]
) -> None:
    original = rules.load_rules

    def patched() -> dict[str, Any]:
        loaded = copy.deepcopy(original())
        change(loaded)
        return loaded

    monkeypatch.setattr(rules, "load_rules", patched)


def test_default_order_decides_an_undecided_header(monkeypatch: pytest.MonkeyPatch) -> None:
    lines, sections = _experience("Pat Smith - Quill Works", "2019 - 2020")
    (before,) = extract_fields(lines, sections).positions
    assert (before.title, before.company) == ("Pat Smith", "Quill Works")

    def company_first(loaded: dict[str, Any]) -> None:
        loaded["fields"]["positions"]["default_order"] = "company-title"

    _patched_rules(monkeypatch, company_first)
    (after,) = extract_fields(lines, sections).positions
    assert (after.title, after.company) == ("Quill Works", "Pat Smith")


def test_a_title_word_in_the_data_decides_a_header(monkeypatch: pytest.MonkeyPatch) -> None:
    lines, sections = _experience("Wizard Foo - Bar Baz", "2019 - 2020")
    (before,) = extract_fields(lines, sections).positions
    assert (before.title, before.company) == ("Wizard Foo", "Bar Baz")

    def company_first(loaded: dict[str, Any]) -> None:
        loaded["fields"]["positions"]["default_order"] = "company-title"

    _patched_rules(monkeypatch, company_first)
    (undecided,) = extract_fields(lines, sections).positions
    assert (undecided.title, undecided.company) == ("Bar Baz", "Wizard Foo")

    def wizard_is_a_title(loaded: dict[str, Any]) -> None:
        loaded["fields"]["positions"]["default_order"] = "company-title"
        loaded["fields"]["positions"]["title_words"].append("wizard")

    _patched_rules(monkeypatch, wizard_is_a_title)
    (decided,) = extract_fields(lines, sections).positions
    assert (decided.title, decided.company) == ("Wizard Foo", "Bar Baz")


# --- determinism and smoke over the fixtures -------------------------------------------------


def test_extract_fields_is_deterministic() -> None:
    lines, sections = _header("Jane Doe", "jane@x.org | 555-0134 | Austin, TX")
    lines = lines + _lines("Registered Nurse - Lakeside Medical Center")
    assert extract_fields(lines, sections) == extract_fields(lines, sections)


def _ok_fixture_paths() -> list[Path]:
    return [
        path
        for path in resume_fixture_files()
        if load_expected(expected_path(path))["status"] == STATUS_OK
    ]


@pytest.mark.parametrize("fixture", _ok_fixture_paths(), ids=lambda p: p.name)
def test_extract_fields_does_not_raise_on_an_ok_fixture(fixture: Path) -> None:
    result = read(fixture)
    assert result.document is not None
    lay = layout(result.document)
    extract_fields(lay.lines, split_sections(lay.lines))


def test_nursing_two_col_has_three_positions_and_a_wrapped_first_bullet() -> None:
    result = read(FIXTURES / "nursing_two_col.pdf")
    assert result.document is not None
    lay = layout(result.document)
    positions = extract_fields(lay.lines, split_sections(lay.lines)).positions
    assert len(positions) == 3
    assert positions[0].bullets[0].text == (
        "Assess and monitor up to five patients per shift and escalate changes early."
    )


# --- review fixes: brackets and word boundaries ---------------------------------------------


def test_a_parenthesised_company_keeps_its_closing_bracket() -> None:
    (position,) = _positions("Nurse - Acme Hospital (Remote) 2019 - 2020")
    assert (position.title, position.company) == ("Nurse", "Acme Hospital (Remote)")
    assert (position.start, position.end) == ("2019", "2020")


def test_a_parenthesised_title_suffix_is_kept() -> None:
    (position,) = _positions("Software Engineer (Contract) - Acme Corp 2019 - 2020")
    assert (position.title, position.company) == ("Software Engineer (Contract)", "Acme Corp")


def test_an_empty_bracket_left_by_the_date_is_dropped() -> None:
    (entry,) = _education(
        "Bachelor of Science in Nursing",
        "Northfield State College (2011 - 2015)",
    )
    assert entry.institution == "Northfield State College"
    assert (entry.start, entry.end) == ("2011", "2015")


def test_a_month_name_inside_a_word_is_not_a_month() -> None:
    found = find_range("Grammar 2019 - 2020")
    assert found is not None
    assert (found.start, found.end) == ("2019", "2020")


def test_a_whole_word_month_still_gives_a_month() -> None:
    found = find_range("Mar 2019 - 2020")
    assert found is not None
    assert found.start == "2019-03"
