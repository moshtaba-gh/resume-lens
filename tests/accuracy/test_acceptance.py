"""End-to-end acceptance checks over the resume fixtures.

Determinism and timing run now. Story 3 enabled the section boundaries and section kinds tests.
Story 4 enabled the positions test and added exact contact, positions, education and totals
checks for the 17 single-column resumes. Story 6 enabled the declared skill recall test (one
strict xfail for nursing_table.pdf) and added the exact declared skill list check. Story 7 added
exact bullet score checks. Story 8 adds exact findability checks against hand-written values
(FINDABILITY_SINGLE and FINDABILITY_MULTI, not in the expected JSON); `analyze_resume` returns
`findability` on `ok` reports. Story 9 un-skips the job threshold test and adds exact job checks;
the hand-labelled job `terms` cover only terms the shipped dictionary can match (re-labelled
after ESCO and O*NET were added).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from resume_lens import analyze_job, analyze_resume
from resume_lens.fields import extract_fields
from resume_lens.layout import layout
from resume_lens.lexicon import load_lexicon
from resume_lens.model import STATUS_OK, LayoutResult, ReadResult
from resume_lens.read import read
from resume_lens.report import build_resume_report
from resume_lens.sections import split_sections
from resume_lens.skills import extract_skills
from tests.accuracy import thresholds
from tests.accuracy.harness import (
    declared_skill_recall,
    is_deterministic,
    keyword_precision_recall,
    load_expected,
    position_accuracy,
    section_accuracy,
    time_one,
)
from tests.conftest import RESUME_FORMATS, expected_path, job_fixture_files, resume_fixture_files

# Single-column resume fixtures (the thresholds for boundaries and dates apply to these only).
SINGLE_COLUMN = tuple(
    sorted(
        name
        for name in RESUME_FORMATS
        if name.endswith("_single")
        or name in {"nursing_table", "nursing_textbox", "detect_flush_right_dates"}
    )
)


def _single_column_files() -> list[Path]:
    return [p for p in resume_fixture_files() if p.name.rsplit(".", 1)[0] in SINGLE_COLUMN]


def _ok_resume_files() -> list[Path]:
    return [p for p in resume_fixture_files() if load_expected(expected_path(p))["status"] == "ok"]


def _read_and_layout(path: Path) -> tuple[ReadResult, LayoutResult | None]:
    result = read(path)
    if result.document is None:
        return result, None
    return result, layout(result.document)


def _fields_report(path: Path) -> dict[str, Any]:
    """The report up to story 6 (skills, no scores), without the scoring stage."""
    _, lay = _read_and_layout(path)
    assert lay is not None
    sections = split_sections(lay.lines)
    fields = extract_fields(lay.lines, sections)
    skills = extract_skills(lay.lines, sections, fields, load_lexicon())
    report = build_resume_report(
        STATUS_OK, layout=lay, sections=sections, fields=fields, skills=skills
    )
    loaded: dict[str, Any] = json.loads(report.to_json())
    return loaded


@pytest.mark.parametrize("fixture", resume_fixture_files(), ids=lambda p: p.name)
def test_output_is_identical_across_runs(fixture: Path) -> None:
    assert is_deterministic(lambda: analyze_resume(fixture).to_json()) is True
    assert thresholds.DETERMINISM == 1.0


@pytest.mark.parametrize("fixture", resume_fixture_files(), ids=lambda p: p.name)
def test_one_call_is_under_the_time_budget(fixture: Path) -> None:
    elapsed = time_one(lambda: analyze_resume(fixture))
    assert elapsed < thresholds.SECONDS_PER_FILE, f"{fixture.name} took {elapsed:.2f}s"


@pytest.mark.parametrize("fixture", resume_fixture_files(), ids=lambda p: p.name)
def test_status_and_warnings_match_expected(fixture: Path) -> None:
    expected = load_expected(expected_path(fixture))
    result, lay = _read_and_layout(fixture)
    assert result.status == expected["status"]
    if lay is not None:
        assert [w.code for w in lay.warnings] == [w["code"] for w in expected["warnings"]]
    else:
        assert expected["warnings"] == []


@pytest.mark.parametrize("fixture", resume_fixture_files(), ids=lambda p: p.name)
def test_read_and_layout_are_deterministic(fixture: Path) -> None:
    first = _read_and_layout(fixture)
    second = _read_and_layout(fixture)
    assert first == second


@pytest.mark.parametrize("fixture", resume_fixture_files(), ids=lambda p: p.name)
def test_read_and_layout_under_time_budget(fixture: Path) -> None:
    elapsed = time_one(lambda: _read_and_layout(fixture))
    assert elapsed < thresholds.SECONDS_PER_FILE, f"{fixture.name} took {elapsed:.2f}s"


@pytest.mark.parametrize("fixture", _single_column_files(), ids=lambda p: p.name)
def test_section_boundaries_meet_threshold(fixture: Path) -> None:
    expected = load_expected(expected_path(fixture))
    for section in expected["sections"]:
        assert "start" in section and "end" in section, f"{fixture.name}: {section['kind']}"
    result, lay = _read_and_layout(fixture)
    assert lay is not None, result.status
    sections = split_sections(lay.lines)
    actual = [{"kind": s.kind, "start": s.start, "end": s.end} for s in sections]
    score = section_accuracy(expected["sections"], actual)
    assert score >= thresholds.SECTION_BOUNDARIES


@pytest.mark.parametrize("fixture", _ok_resume_files(), ids=lambda p: p.name)
def test_section_kinds_match_expected(fixture: Path) -> None:
    expected = load_expected(expected_path(fixture))
    _, lay = _read_and_layout(fixture)
    assert lay is not None
    kinds = [s.kind for s in split_sections(lay.lines)]
    assert kinds == [s["kind"] for s in expected["sections"]]


@pytest.mark.parametrize("fixture", _single_column_files(), ids=lambda p: p.name)
def test_positions_and_dates_meet_threshold(fixture: Path) -> None:
    """Story 4 added `positions` to each single-column resume's expected JSON."""
    expected = load_expected(expected_path(fixture))
    actual = _fields_report(fixture)
    score = position_accuracy(expected["positions"], actual["positions"])
    assert score >= thresholds.POSITIONS_AND_DATES


@pytest.mark.parametrize("fixture", _single_column_files(), ids=lambda p: p.name)
def test_contact_matches_expected(fixture: Path) -> None:
    expected = load_expected(expected_path(fixture))
    assert "contact" in expected, f"{fixture.name}: no hand-written contact"
    contact = _fields_report(fixture)["contact"]
    for key in ("name", "email", "phone", "links", "location"):
        assert contact[key] == expected["contact"][key], f"{fixture.name}: {key}"


@pytest.mark.parametrize("fixture", _single_column_files(), ids=lambda p: p.name)
def test_positions_match_expected_exactly(fixture: Path) -> None:
    expected = load_expected(expected_path(fixture))
    assert "positions" in expected, f"{fixture.name}: no hand-written positions"
    positions = _fields_report(fixture)["positions"]
    assert len(positions) == len(expected["positions"]), fixture.name
    for got, want in zip(positions, expected["positions"], strict=True):
        for key in ("title", "company", "start", "end", "current", "duration_months"):
            assert got[key] == want[key], f"{fixture.name}: {want['title']} {key}"
        assert [b["text"] for b in got["bullets"]] == want["bullets"], fixture.name


@pytest.mark.parametrize("fixture", _single_column_files(), ids=lambda p: p.name)
def test_education_matches_expected(fixture: Path) -> None:
    expected = load_expected(expected_path(fixture))
    assert "education" in expected, f"{fixture.name}: no hand-written education"
    assert _fields_report(fixture)["education"] == expected["education"], fixture.name


@pytest.mark.parametrize("fixture", _single_column_files(), ids=lambda p: p.name)
def test_experience_totals_match_expected(fixture: Path) -> None:
    expected = load_expected(expected_path(fixture))
    assert "total_experience_months" in expected, f"{fixture.name}: no hand-written totals"
    actual = _fields_report(fixture)
    assert actual["total_experience_months"] == expected["total_experience_months"]
    assert actual["open_ended_since"] == expected["open_ended_since"]


@pytest.mark.parametrize("fixture", _ok_resume_files(), ids=lambda p: p.name)
def test_fields_do_not_raise_on_any_ok_fixture(fixture: Path) -> None:
    _, lay = _read_and_layout(fixture)
    assert lay is not None
    extract_fields(lay.lines, split_sections(lay.lines))


def _declared_skill_files() -> list[Any]:
    """The ok resumes; nursing_table.pdf is a strict xfail (PDF table cells, see Dev notes)."""
    params: list[Any] = []
    for path in _ok_resume_files():
        if path.name == "nursing_table.pdf":
            params.append(
                pytest.param(
                    path,
                    marks=pytest.mark.xfail(
                        strict=True,
                        reason=(
                            "PDF table cells reach skills as space-separated text; "
                            "needs layout cell gaps (later story)"
                        ),
                    ),
                    id=path.name,
                )
            )
        else:
            params.append(pytest.param(path, id=path.name))
    return params


@pytest.mark.parametrize("fixture", _declared_skill_files())
def test_declared_skill_recall_meets_threshold(fixture: Path) -> None:
    """Story 6: each ok resume's `declared_skills` are found as declared skills."""
    expected = load_expected(expected_path(fixture))
    actual = _fields_report(fixture)
    score = declared_skill_recall(expected["declared_skills"], actual["skills"])
    assert score >= thresholds.DECLARED_SKILL_RECALL


@pytest.mark.parametrize(
    "fixture",
    [p for p in _ok_resume_files() if p.name != "nursing_table.pdf"],
    ids=lambda p: p.name,
)
def test_declared_skill_lists_are_exact(fixture: Path) -> None:
    expected = load_expected(expected_path(fixture))
    declared = [s["name"] for s in _fields_report(fixture)["skills"] if s["origin"] == "declared"]
    assert sorted(declared) == sorted(expected["declared_skills"]), fixture.name


def _report(path: Path) -> dict[str, Any]:
    """The full public report (story 7: scores included) as a plain dict."""
    loaded: dict[str, Any] = json.loads(analyze_resume(path).to_json())
    return loaded


# Hand-written Findability values (story 8), derived from scoring-rules and the fixtures'
# sections, warnings and contact; keyed by file name. Each tuple is (headings, reading_order,
# contact, total) for the single-column files and (headings, reading_order) for the rest.
FINDABILITY_SINGLE: dict[str, tuple[float, float, float, float]] = {
    "accounting_single.docx": (37.5, 43.8, 18.7, 100.0),
    "accounting_single.pdf": (37.5, 43.8, 18.7, 100.0),
    "construction_single.docx": (37.5, 43.8, 18.7, 100.0),
    "construction_single.pdf": (37.5, 43.8, 18.7, 100.0),
    "detect_flush_right_dates.pdf": (37.5, 43.8, 18.7, 100.0),
    "nursing_single.docx": (37.5, 43.8, 18.7, 100.0),
    "nursing_single.pdf": (37.5, 43.8, 18.7, 100.0),
    "sales_single.docx": (37.5, 43.8, 18.7, 100.0),
    "sales_single.pdf": (37.5, 43.8, 18.7, 100.0),
    "software_single.docx": (37.5, 43.8, 18.7, 100.0),
    "software_single.pdf": (37.5, 43.8, 18.7, 100.0),
    "teaching_single.docx": (37.5, 43.8, 18.7, 100.0),
    "teaching_single.pdf": (37.5, 43.8, 18.7, 100.0),
    "nursing_table.docx": (37.5, 0.0, 18.8, 56.3),
    "nursing_table.pdf": (37.5, 0.0, 18.8, 56.3),
    "nursing_textbox.docx": (37.5, 6.3, 18.7, 62.5),
    "nursing_textbox.pdf": (37.5, 6.3, 18.7, 62.5),
}

FINDABILITY_MULTI: dict[str, tuple[float, float]] = {
    "nursing_two_col.docx": (37.5, 43.8),
    "nursing_two_col.pdf": (37.5, 43.8),
    "detect_narrow_sidebar.pdf": (37.5, 43.8),
    "detect_sparse_sidebar.pdf": (37.5, 43.8),
    "nursing_two_col_mixed.pdf": (37.5, 12.5),
}


def _fixture(name: str) -> Path:
    matches = [p for p in resume_fixture_files() if p.name == name]
    assert len(matches) == 1, name
    return matches[0]


@pytest.mark.parametrize("fixture", _single_column_files(), ids=lambda p: p.name)
def test_findability_matches_hand_values_single_column(fixture: Path) -> None:
    assert fixture.name in FINDABILITY_SINGLE, f"{fixture.name}: no hand-written findability"
    headings, reading_order, contact, total = FINDABILITY_SINGLE[fixture.name]
    findability = _report(fixture)["findability"]
    assert findability["parts"] == {
        "headings": headings,
        "reading_order": reading_order,
        "contact": contact,
    }, fixture.name
    assert findability["total"] == total, fixture.name
    assert findability["focus_skills_provided"] is False, fixture.name
    assert findability["rescaled"] is True, fixture.name


@pytest.mark.parametrize(
    "fixture",
    [p for p in resume_fixture_files() if p.name in FINDABILITY_MULTI],
    ids=lambda p: p.name,
)
def test_findability_two_column_parts(fixture: Path) -> None:
    headings, reading_order = FINDABILITY_MULTI[fixture.name]
    parts = _report(fixture)["findability"]["parts"]
    assert parts["headings"] == headings, fixture.name
    assert parts["reading_order"] == reading_order, fixture.name


def test_findability_is_deterministic_for_pdf_and_docx() -> None:
    for name in ("nursing_single.pdf", "nursing_single.docx"):
        fixture = _fixture(name)
        assert _report(fixture)["findability"] == _report(fixture)["findability"], name


def test_image_only_resume_has_no_findability() -> None:
    assert _report(_fixture("image_only.pdf"))["findability"] is None


@pytest.mark.parametrize("fixture", _single_column_files(), ids=lambda p: p.name)
def test_bullet_scores_match_expected_exactly(fixture: Path) -> None:
    """Story 7 added `bullets_scored` and `bullet_score` to each single-column resume."""
    expected = load_expected(expected_path(fixture))
    assert "bullets_scored" in expected, f"{fixture.name}: no hand-written bullet scores"
    report = _report(fixture)
    assert report["bullet_score"] == expected["bullet_score"], fixture.name
    got = [(b["score"], b["failed_rules"]) for p in report["positions"] for b in p["bullets"]]
    want = [(e["score"], e["failed_rules"]) for e in expected["bullets_scored"]]
    assert got == want, fixture.name
    for position in report["positions"]:
        for bullet in position["bullets"]:
            assert bullet["advice"] == [], fixture.name


@pytest.mark.parametrize("fixture", _ok_resume_files(), ids=lambda p: p.name)
def test_every_ok_fixture_has_scores_or_no_bullets(fixture: Path) -> None:
    report = _report(fixture)
    assert report["status"] == STATUS_OK, fixture.name
    bullets = [b for p in report["positions"] for b in p["bullets"]]
    for bullet in bullets:
        assert isinstance(bullet["score"], float), fixture.name
        assert 0 <= bullet["score"] <= 100, fixture.name
    assert (report["bullet_score"] is not None) == bool(bullets), fixture.name


@pytest.mark.parametrize("fixture", job_fixture_files(), ids=lambda p: p.name)
def test_job_keywords_meet_thresholds(fixture: Path) -> None:
    """Hand-labelled `terms` limited to what the shipped dictionary can match (story 9).

    Re-labelled by reading each text after ESCO and O*NET were added: every term the dictionary
    knows that appears in the text. Re-label again whenever the dictionary changes.
    """
    expected = load_expected(expected_path(fixture))
    report = json.loads(analyze_job(fixture.read_text(encoding="utf-8")).to_json())
    precision, recall = keyword_precision_recall(expected["terms"], report["keywords"])
    assert recall >= thresholds.JOB_KEYWORD_RECALL
    assert precision >= thresholds.JOB_KEYWORD_PRECISION


@pytest.mark.parametrize("fixture", job_fixture_files(), ids=lambda p: p.name)
def test_job_keywords_match_hand_values_exactly(fixture: Path) -> None:
    expected = load_expected(expected_path(fixture))
    report = json.loads(analyze_job(fixture.read_text(encoding="utf-8")).to_json())
    assert report["status"] == "ok"
    assert report["title"] == expected["title"]
    assert report["keywords"] == expected["keywords"]
