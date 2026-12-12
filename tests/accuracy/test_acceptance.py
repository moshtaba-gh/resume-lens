"""End-to-end acceptance checks over the resume fixtures.

Determinism and timing run now. Story 3 enabled the section boundaries and section kinds tests.
The other accuracy assertions are present but skipped; each owning story removes its skip when its
stage is implemented.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from resume_lens import analyze_resume
from resume_lens.layout import layout
from resume_lens.model import LayoutResult, ReadResult
from resume_lens.read import read
from resume_lens.sections import split_sections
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


def _report(path: Path) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(analyze_resume(path).to_json())
    return loaded


def _read_and_layout(path: Path) -> tuple[ReadResult, LayoutResult | None]:
    result = read(path)
    if result.document is None:
        return result, None
    return result, layout(result.document)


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


@pytest.mark.skip(reason="story 4")
@pytest.mark.parametrize("fixture", _single_column_files(), ids=lambda p: p.name)
def test_positions_and_dates_meet_threshold(fixture: Path) -> None:
    """Story 4 adds `positions` to each resume's expected JSON."""
    expected = load_expected(expected_path(fixture))
    actual = _report(fixture)
    score = position_accuracy(expected["positions"], actual["positions"])
    assert score >= thresholds.POSITIONS_AND_DATES


@pytest.mark.skip(reason="story 6")
@pytest.mark.parametrize("fixture", resume_fixture_files(), ids=lambda p: p.name)
def test_declared_skill_recall_meets_threshold(fixture: Path) -> None:
    """Story 6 adds `declared_skills` to each resume's expected JSON."""
    expected = load_expected(expected_path(fixture))
    actual = _report(fixture)
    score = declared_skill_recall(expected["declared_skills"], actual["skills"])
    assert score >= thresholds.DECLARED_SKILL_RECALL


@pytest.mark.skip(reason="story 9")
@pytest.mark.parametrize("fixture", job_fixture_files(), ids=lambda p: p.name)
def test_job_keywords_meet_thresholds(fixture: Path) -> None:
    """Story 9 adds the hand-labelled `terms` to each job's expected JSON."""
    from resume_lens import analyze_job

    expected = load_expected(expected_path(fixture))
    report = json.loads(analyze_job(fixture.read_text(encoding="utf-8")).to_json())
    precision, recall = keyword_precision_recall(expected["terms"], report["keywords"])
    assert recall >= thresholds.JOB_KEYWORD_RECALL
    assert precision >= thresholds.JOB_KEYWORD_PRECISION
