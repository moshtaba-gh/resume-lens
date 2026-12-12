"""Unit tests for the Findability score (story 8). Inputs are built by hand; values are exact."""

from __future__ import annotations

from fractions import Fraction

from resume_lens.model import (
    Contact,
    FindabilityResult,
    LayoutResult,
    LayoutWarning,
    Section,
    Skill,
)
from resume_lens.scoring.findability import score_findability

# A focus key that no skill carries: the focus part is 0 and the rescale is off, so the
# raw part values are compared directly.
RAW_FOCUS = ("unrelated",)

ALL_CONTACT = Contact(
    name="Jane Doe",
    email="jane@example.com",
    phone="+1 555 0100",
    links=("https://example.com/jane",),
)


def _layout(*codes: str) -> LayoutResult:
    warnings = tuple(LayoutWarning(code, 1, None) for code in codes)
    return LayoutResult(lines=(), warnings=warnings)


def _section(kind: str, heading_line: int | None = 0) -> Section:
    text = None if heading_line is None else kind.title()
    return Section(kind, heading_line, text, 0, 1)


def _four_headed_sections() -> tuple[Section, ...]:
    return (
        _section("header", None),
        _section("summary", 1),
        _section("experience", 5),
        _section("education", 9),
        _section("skills", 12),
    )


def _skill(name: str, key: str, origin: str = "declared") -> Skill:
    return Skill(name=name, key=key, canonical=None, origin=origin)


def _parts(result: FindabilityResult) -> dict[str, Fraction]:
    return dict(result.parts)


# headings -------------------------------------------------------------------------------------


def test_headings_all_four_kinds_give_thirty() -> None:
    result = score_findability(_layout(), _four_headed_sections(), None, (), RAW_FOCUS)
    assert _parts(result)["headings"] == Fraction(30)


def test_headings_summary_and_skills_only_give_fifteen() -> None:
    sections = (_section("summary", 1), _section("skills", 4))
    result = score_findability(_layout(), sections, None, (), RAW_FOCUS)
    assert _parts(result)["headings"] == Fraction(15)


def test_headings_section_without_heading_line_is_not_counted() -> None:
    sections = (_section("experience", None),)
    result = score_findability(_layout(), sections, None, (), RAW_FOCUS)
    assert _parts(result)["headings"] == Fraction(0)


def test_headings_kind_counts_once_for_two_sections() -> None:
    sections = (_section("experience", 2), _section("experience", 8))
    result = score_findability(_layout(), sections, None, (), RAW_FOCUS)
    assert _parts(result)["headings"] == Fraction(15, 2)


def test_headings_other_kinds_and_header_give_zero() -> None:
    sections = (
        _section("header", 0),
        _section("projects", 3),
        _section("certifications", 6),
        _section("other", 9),
    )
    result = score_findability(_layout(), sections, None, (), RAW_FOCUS)
    assert _parts(result)["headings"] == Fraction(0)


def test_headings_no_sections_give_zero() -> None:
    result = score_findability(_layout(), (), None, (), RAW_FOCUS)
    assert _parts(result)["headings"] == Fraction(0)


# reading order -------------------------------------------------------------------------------


def test_reading_order_without_warnings_is_full() -> None:
    result = score_findability(_layout(), (), None, (), RAW_FOCUS)
    assert _parts(result)["reading_order"] == Fraction(35)


def test_reading_order_two_columns_costs_nothing() -> None:
    result = score_findability(_layout("two_columns"), (), None, (), RAW_FOCUS)
    assert _parts(result)["reading_order"] == Fraction(35)


def test_reading_order_unknown_code_costs_nothing() -> None:
    result = score_findability(_layout("something_new"), (), None, (), RAW_FOCUS)
    assert _parts(result)["reading_order"] == Fraction(35)


def test_reading_order_merged_columns_costs_twenty_five() -> None:
    result = score_findability(_layout("merged_columns"), (), None, (), RAW_FOCUS)
    assert _parts(result)["reading_order"] == Fraction(10)


def test_reading_order_text_box_costs_thirty() -> None:
    result = score_findability(_layout("text_box"), (), None, (), RAW_FOCUS)
    assert _parts(result)["reading_order"] == Fraction(5)


def test_reading_order_table_costs_thirty_five() -> None:
    result = score_findability(_layout("table"), (), None, (), RAW_FOCUS)
    assert _parts(result)["reading_order"] == Fraction(0)


def test_reading_order_is_clamped_at_zero() -> None:
    result = score_findability(_layout("merged_columns", "text_box"), (), None, (), RAW_FOCUS)
    assert _parts(result)["reading_order"] == Fraction(0)


def test_reading_order_repeated_code_is_penalised_once() -> None:
    result = score_findability(_layout("merged_columns", "merged_columns"), (), None, (), RAW_FOCUS)
    assert _parts(result)["reading_order"] == Fraction(10)


def test_reading_order_table_and_merged_columns_clamp_to_zero() -> None:
    result = score_findability(_layout("table", "merged_columns"), (), None, (), RAW_FOCUS)
    assert _parts(result)["reading_order"] == Fraction(0)


# contact -------------------------------------------------------------------------------------


def test_contact_all_fields_give_fifteen() -> None:
    result = score_findability(_layout(), (), ALL_CONTACT, (), RAW_FOCUS)
    assert _parts(result)["contact"] == Fraction(15)


def test_contact_email_only_gives_six() -> None:
    contact = Contact(name=None, email="a@b.co", phone=None)
    result = score_findability(_layout(), (), contact, (), RAW_FOCUS)
    assert _parts(result)["contact"] == Fraction(6)


def test_contact_phone_and_link_give_six() -> None:
    contact = Contact(name=None, email=None, phone="555", links=("https://x.example",))
    result = score_findability(_layout(), (), contact, (), RAW_FOCUS)
    assert _parts(result)["contact"] == Fraction(6)


def test_contact_name_and_email_give_nine() -> None:
    contact = Contact(name="Jane", email="a@b.co", phone=None)
    result = score_findability(_layout(), (), contact, (), RAW_FOCUS)
    assert _parts(result)["contact"] == Fraction(9)


def test_contact_empty_links_and_no_name_give_email_and_phone_only() -> None:
    contact = Contact(name=None, email="a@b.co", phone="555", links=())
    result = score_findability(_layout(), (), contact, (), RAW_FOCUS)
    assert _parts(result)["contact"] == Fraction(9)


def test_contact_empty_strings_count_as_missing() -> None:
    result = score_findability(_layout(), (), Contact(None, "", None), (), RAW_FOCUS)
    assert _parts(result)["contact"] == Fraction(0)


def test_contact_none_gives_zero() -> None:
    result = score_findability(_layout(), (), None, (), RAW_FOCUS)
    assert _parts(result)["contact"] == Fraction(0)


# focus skills --------------------------------------------------------------------------------


def test_focus_both_keys_matched_by_found_and_declared_gives_twenty() -> None:
    skills = (_skill("Python", "python", "found"), _skill("SQL", "sql", "declared"))
    result = score_findability(_layout(), (), None, skills, ("python", "sql"))
    assert _parts(result)["focus_skills"] == Fraction(20)


def test_focus_one_match_of_two_gives_ten() -> None:
    skills = (_skill("Python", "python", "found"),)
    result = score_findability(_layout(), (), None, skills, ("python", "sql"))
    assert _parts(result)["focus_skills"] == Fraction(10)


def test_focus_no_skills_gives_zero() -> None:
    result = score_findability(_layout(), (), None, (), ("python", "sql"))
    assert _parts(result)["focus_skills"] == Fraction(0)


def test_focus_matches_on_key_not_name() -> None:
    skills = (_skill("python", "ruby", "found"),)
    result = score_findability(_layout(), (), None, skills, ("python",))
    assert _parts(result)["focus_skills"] == Fraction(0)


def test_focus_three_keys_one_match_is_twenty_thirds() -> None:
    skills = (_skill("Go", "go", "declared"),)
    result = score_findability(_layout(), (), None, skills, ("a", "b", "go"))
    assert _parts(result)["focus_skills"] == Fraction(20, 3)


# rescale -------------------------------------------------------------------------------------


def test_rescale_without_focus_drops_part_and_scales_perfect_input() -> None:
    result = score_findability(_layout(), _four_headed_sections(), ALL_CONTACT, (), ())
    assert tuple(name for name, _ in result.parts) == ("headings", "reading_order", "contact")
    assert result.focus_skills_provided is False
    assert result.rescaled is True
    parts = _parts(result)
    assert parts["headings"] == Fraction(75, 2)
    assert parts["reading_order"] == Fraction(175, 4)
    assert parts["contact"] == Fraction(75, 4)
    assert result.total == Fraction(100)


def test_rescale_all_zero_input_gives_zero_total() -> None:
    layout = _layout("table", "merged_columns", "text_box")
    result = score_findability(layout, (), None, (), ())
    assert result.total == Fraction(0)
    assert result.rescaled is True


def test_with_focus_all_four_parts_and_no_rescale() -> None:
    result = score_findability(_layout(), _four_headed_sections(), ALL_CONTACT, (), ("python",))
    assert tuple(name for name, _ in result.parts) == (
        "headings",
        "reading_order",
        "contact",
        "focus_skills",
    )
    assert result.focus_skills_provided is True
    assert result.rescaled is False
    assert _parts(result)["headings"] == Fraction(30)


# types and determinism -----------------------------------------------------------------------


def test_result_values_are_fractions_and_calls_are_repeatable() -> None:
    args = (
        _layout("merged_columns"),
        _four_headed_sections(),
        ALL_CONTACT,
        (_skill("Python", "python", "found"),),
        ("python", "sql"),
    )
    first = score_findability(*args)
    second = score_findability(*args)
    assert first == second
    assert isinstance(first.total, Fraction)
    for _, value in first.parts:
        assert isinstance(value, Fraction)
    for _, value in second.parts:
        assert isinstance(value, Fraction)
