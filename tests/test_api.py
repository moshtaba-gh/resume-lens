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


def test_ok_resume_carries_bullet_scores_and_no_findability_yet() -> None:
    # Story 7 fills the bullet scores. Story 8 adds findability and updates this test.
    report = analyze_resume(FIXTURES / "nursing_single.pdf")
    assert report.status == "ok"
    assert report.bullet_score == 61.3
    assert report.findability is None
    assert [b.score for b in report.positions[0].bullets] == [85.0, 55.0, 55.0]
    assert analyze_resume(FIXTURES / "software_single.docx").bullet_score == 67.9
    assert analyze_resume(FIXTURES / "image_only.pdf").bullet_score is None


def test_job_text_too_short_to_judge_is_unreadable_until_lexicon() -> None:
    # extract_keywords stub raises (story 9); story 9 updates this test.
    assert analyze_job("text").status == "unreadable"


def test_french_job_text_is_not_english() -> None:
    report = analyze_job(FRENCH)
    assert report.status == "not_english"


def test_empty_and_none_focus_skills_behave_the_same() -> None:
    none_report = analyze_resume(b"x", focus_skills=None)
    empty_report = analyze_resume(b"x", focus_skills=[])
    assert none_report.to_json() == empty_report.to_json()


def test_tuple_focus_skills_are_accepted() -> None:
    assert analyze_resume(b"x", focus_skills=("Python",)).status == "unreadable"
