from __future__ import annotations

import io
import pathlib
from typing import Any, cast

import pytest
from reportlab.pdfgen import canvas  # type: ignore[import-untyped]

from resume_lens import analyze_job, analyze_resume, rules

FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "resumes"
FRENCH = (
    "Je travaille comme infirmière dans un grand hôpital depuis six ans. Mon équipe s'occupe "
    "des patients et je forme les nouveaux collègues. Nous préparons les traitements avec les "
    "médecins chaque matin, puis nous suivons leur évolution pendant la journée."
)


def test_wrong_source_type_raises_type_error() -> None:
    with pytest.raises(TypeError):
        analyze_resume(cast(Any, 123))


def test_wrong_focus_skills_type_raises_type_error() -> None:
    with pytest.raises(TypeError):
        analyze_resume(b"x", focus_skills=cast(Any, "Python"))


def test_wrong_job_text_type_raises_type_error() -> None:
    with pytest.raises(TypeError):
        analyze_job(cast(Any, None))


@pytest.mark.parametrize(
    "call",
    [
        lambda: analyze_resume(b"not a pdf"),
        lambda: analyze_resume("/does/not/exist.pdf"),
        lambda: analyze_resume(pathlib.Path("/does/not/exist.pdf")),
    ],
    ids=["bytes", "missing-str-path", "missing-pathlike"],
)
def test_unreadable_inputs_return_unreadable_and_never_raise(call: Any) -> None:
    report = call()
    assert report.status == "unreadable"


def _french_pdf() -> bytes:
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=(612, 792), invariant=1)
    pdf.setFont("Helvetica", 10)
    y = 720
    for line in FRENCH.split(". "):
        pdf.drawString(72, y, line)
        y -= 16
    pdf.showPage()
    pdf.save()
    return buf.getvalue()


def test_empty_bytes_are_unreadable() -> None:
    assert analyze_resume(b"").status == "unreadable"


def test_image_only_pdf_is_no_text_layer_with_empty_report() -> None:
    report = analyze_resume(FIXTURES / "image_only.pdf")
    assert report.status == "no_text_layer"
    assert report.text == ""
    assert report.sections == []
    assert report.skills == []
    assert report.positions == []
    assert report.education == []
    assert report.findability is None


def test_french_pdf_is_not_english() -> None:
    report = analyze_resume(_french_pdf())
    assert report.status == "not_english"
    assert report.text == ""


def test_pdf_with_magic_over_max_bytes_is_too_large() -> None:
    max_bytes = rules.load_rules()["read"]["max_bytes"]
    assert analyze_resume(b"%PDF-" + b"0" * (max_bytes + 1)).status == "too_large"


def test_ok_resume_carries_bullet_scores_and_findability() -> None:
    report = analyze_resume(FIXTURES / "nursing_single.pdf")
    assert report.status == "ok"
    assert report.bullet_score == 61.3
    assert [b.score for b in report.positions[0].bullets] == [85.0, 55.0, 55.0]
    assert analyze_resume(FIXTURES / "software_single.docx").bullet_score == 67.9
    assert analyze_resume(FIXTURES / "image_only.pdf").bullet_score is None

    assert report.findability is not None
    assert report.findability.parts == {"headings": 37.5, "reading_order": 43.8, "contact": 18.7}
    assert report.findability.total == 100.0
    assert report.findability.focus_skills_provided is False
    assert report.findability.rescaled is True
    table = analyze_resume(FIXTURES / "nursing_table.pdf")
    assert table.findability is not None
    assert table.findability.total == 56.3
    assert analyze_resume(FIXTURES / "image_only.pdf").findability is None


def test_focus_skills_go_through_the_lexicon() -> None:
    fixture = FIXTURES / "nursing_single.pdf"
    cases: list[tuple[list[str], float, float]] = [
        (["Triage", "Telemetry", "Kubernetes", "triage"], 13.3, 93.3),
        (["IV therapy", "Charting"], 20.0, 100.0),
        (["Kubernetes"], 0.0, 80.0),
    ]
    for focus, focus_part, total in cases:
        report = analyze_resume(fixture, focus_skills=focus)
        assert report.findability is not None, focus
        assert report.findability.parts == {
            "headings": 30.0,
            "reading_order": 35.0,
            "contact": 15.0,
            "focus_skills": focus_part,
        }, focus
        assert report.findability.total == total, focus
        assert report.findability.focus_skills_provided is True
        assert report.findability.rescaled is False

    empty = analyze_resume(fixture, focus_skills=[])
    none = analyze_resume(fixture, focus_skills=None)
    assert empty.to_json() == none.to_json()


def test_job_text_without_known_terms_is_ok_and_empty() -> None:
    empty = analyze_job("")
    assert empty.status == "ok"
    assert empty.title is None
    assert empty.keywords == []
    # Story 9 AC 2 says title null here, but the AC 3 title rule makes a one-word first line
    # a title. The rule is kept; this expectation follows it. Owner to decide (see report).
    short = analyze_job("text")
    assert short.status == "ok"
    assert short.title == "text"
    assert short.keywords == []


def test_job_keywords_end_to_end() -> None:
    report = analyze_job("Python Developer\nRequired: Python or Go.")
    assert report.title == "Python Developer"
    assert [(k.term, k.level, k.weight, k.group) for k in report.keywords] == [
        ("Python", "required", 2.5, 1),
        ("Go", "required", 2.0, 1),
    ]


def test_job_fixture_is_deterministic() -> None:
    text = (FIXTURES.parent / "jobs" / "software.txt").read_text(encoding="utf-8")
    assert analyze_job(text).to_json() == analyze_job(text).to_json()


def test_french_job_text_is_not_english() -> None:
    report = analyze_job(FRENCH)
    assert report.status == "not_english"


def test_empty_and_none_focus_skills_behave_the_same() -> None:
    none_report = analyze_resume(b"x", focus_skills=None)
    empty_report = analyze_resume(b"x", focus_skills=[])
    assert none_report.to_json() == empty_report.to_json()


def test_tuple_focus_skills_are_accepted() -> None:
    assert analyze_resume(b"x", focus_skills=("Python",)).status == "unreadable"
