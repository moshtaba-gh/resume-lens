from __future__ import annotations

from fractions import Fraction

import pytest
from pydantic import ValidationError

from resume_lens import rules
from resume_lens.model import (
    STATUS_NO_TEXT_LAYER,
    STATUS_NOT_ENGLISH,
    STATUS_OK,
    STATUS_TOO_LARGE,
    STATUS_UNREADABLE,
    JobKeyword,
    JobResult,
    LayoutResult,
    LayoutWarning,
    Line,
    Section,
)
from resume_lens.report import SCHEMA_VERSION, JobReport, ResumeReport
from resume_lens.report.build import build_job_report, build_resume_report
from resume_lens.report.models import (
    KNOWN_LEVELS,
    KNOWN_ORIGINS,
    KNOWN_SECTION_KINDS,
    KNOWN_STATUS,
    KNOWN_WARNING_CODES,
    ReportBullet,
    ReportContact,
    ReportEducation,
    ReportFindability,
    ReportKeyword,
    ReportPosition,
    ReportSection,
    ReportSkill,
    ReportWarning,
)

NON_OK = [STATUS_NOT_ENGLISH, STATUS_NO_TEXT_LAYER, STATUS_UNREADABLE, STATUS_TOO_LARGE]


def test_schema_version_is_one() -> None:
    assert SCHEMA_VERSION == 1
    assert ResumeReport(rules_version="1.x", status="ok", method_note="m").schema_version == 1
    assert JobReport(rules_version="1.x", status="ok", method_note="m").schema_version == 1


@pytest.mark.parametrize(
    ("model", "fields"),
    [
        (
            ResumeReport,
            [
                "rules_version",
                "schema_version",
                "status",
                "method_note",
                "text",
                "warnings",
                "sections",
                "contact",
                "positions",
                "total_experience_months",
                "open_ended_since",
                "education",
                "skills",
                "bullet_score",
                "findability",
            ],
        ),
        (
            JobReport,
            ["schema_version", "rules_version", "status", "method_note", "title", "keywords"],
        ),
        (ReportWarning, ["code", "page", "excerpt"]),
        (ReportSection, ["kind", "heading", "start", "end"]),
        (ReportContact, ["name", "email", "phone", "links", "location"]),
        (ReportBullet, ["bullet_id", "text", "score", "failed_rules", "advice"]),
        (
            ReportPosition,
            ["title", "company", "start", "end", "current", "duration_months", "bullets", "skills"],
        ),
        (ReportEducation, ["degree", "field", "institution", "start", "end"]),
        (ReportSkill, ["name", "canonical", "origin", "positions"]),
        (ReportFindability, ["total", "parts", "focus_skills_provided", "rescaled"]),
        (ReportKeyword, ["term", "canonical", "level", "weight", "group"]),
    ],
    ids=lambda v: v.__name__ if isinstance(v, type) else "",
)
def test_exact_field_names(model: type, fields: list[str]) -> None:
    assert list(model.model_fields) == fields  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    "model",
    [
        ResumeReport,
        JobReport,
        ReportWarning,
        ReportSection,
        ReportContact,
        ReportBullet,
        ReportPosition,
        ReportEducation,
        ReportSkill,
        ReportFindability,
        ReportKeyword,
    ],
    ids=lambda m: m.__name__,
)
def test_extra_fields_are_forbidden(model: type) -> None:
    assert model.model_config.get("extra") == "forbid"  # type: ignore[attr-defined]
    assert model.model_config.get("frozen") is True  # type: ignore[attr-defined]


def test_unknown_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ResumeReport.model_validate(
            {"rules_version": "1.x", "status": "ok", "method_note": "m", "surprise": 1}
        )


def test_unknown_status_and_codes_are_accepted() -> None:
    report = ResumeReport(rules_version="1.x", status="from_the_future", method_note="m")
    assert report.status == "from_the_future"
    warning = ReportWarning(code="some_new_code")
    assert warning.code == "some_new_code"
    section = ReportSection(kind="volunteering", start=0, end=1)
    assert section.kind == "volunteering"
    job = JobReport(rules_version="1.x", status="new_status", method_note="m")
    assert job.status == "new_status"


def test_known_constants_match_the_field_annotations() -> None:
    assert KNOWN_STATUS == ("ok", "not_english", "no_text_layer", "unreadable", "too_large")
    assert KNOWN_WARNING_CODES == ("two_columns", "merged_columns", "table", "text_box")
    assert KNOWN_SECTION_KINDS == (
        "header",
        "summary",
        "experience",
        "education",
        "skills",
        "projects",
        "certifications",
        "other",
    )
    assert KNOWN_ORIGINS == ("declared", "found")
    assert KNOWN_LEVELS == ("required", "preferred", "unspecified")
    status_field = ResumeReport.model_fields["status"]
    assert status_field.json_schema_extra == {"x-known-values": list(KNOWN_STATUS)}


@pytest.mark.parametrize("status", NON_OK)
def test_non_ok_resume_report_is_empty_but_carries_metadata(status: str) -> None:
    report = build_resume_report(status)
    assert report.status == status
    assert report.text == ""
    assert report.warnings == []
    assert report.sections == []
    assert report.positions == []
    assert report.education == []
    assert report.skills == []
    assert report.contact is None
    assert report.total_experience_months is None
    assert report.open_ended_since is None
    assert report.bullet_score is None
    assert report.findability is None
    assert report.method_note == rules.method_note() != ""
    assert report.rules_version == rules.rules_version()
    assert report.schema_version == 1


def test_non_ok_resume_report_ignores_other_arguments() -> None:
    layout = LayoutResult(lines=(Line(0, "Jane", 1),))
    report = build_resume_report(
        STATUS_UNREADABLE,
        layout=layout,
        sections=(Section("header", None, None, 0, 1),),
    )
    assert report.text == ""
    assert report.sections == []


def test_ok_resume_report_maps_layout_and_sections() -> None:
    layout = LayoutResult(
        lines=(Line(0, "Jane Example", 1), Line(1, "Summary", 1), Line(2, "Nurse", 1)),
        warnings=(LayoutWarning("two_columns", 1, "left | right"),),
    )
    sections = (
        Section("header", None, None, 0, 1),
        Section("summary", 1, "Summary", 1, 3),
    )
    report = build_resume_report(STATUS_OK, layout=layout, sections=sections)
    assert report.status == "ok"
    assert report.text == "Jane Example\nSummary\nNurse"
    assert report.warnings == [ReportWarning(code="two_columns", page=1, excerpt="left | right")]
    assert report.sections == [
        ReportSection(kind="header", heading=None, start=0, end=1),
        ReportSection(kind="summary", heading="Summary", start=1, end=3),
    ]
    assert report.contact is None and report.bullet_score is None


@pytest.mark.parametrize("status", [STATUS_OK, STATUS_NOT_ENGLISH, STATUS_UNREADABLE])
def test_job_report_carries_method_note(status: str) -> None:
    report = build_job_report(status)
    assert report.status == status
    assert report.method_note == rules.method_note() != ""
    assert report.rules_version == rules.rules_version()
    assert report.schema_version == 1
    assert report.keywords == []
    assert report.title is None


def test_ok_job_report_maps_result() -> None:
    result = JobResult(
        title="Registered Nurse",
        keywords=(
            JobKeyword("SQL", None, "required", Fraction(1), None),
            JobKeyword("Python", "Python", "preferred", Fraction(1, 2), 1),
        ),
    )
    report = build_job_report(STATUS_OK, result)
    assert report.title == "Registered Nurse"
    assert report.keywords[1] == ReportKeyword(
        term="Python", canonical="Python", level="preferred", weight=0.5, group=1
    )


def test_to_json_round_trips_and_is_stable() -> None:
    report = build_resume_report(STATUS_NO_TEXT_LAYER)
    first = report.to_json()
    assert report.to_json() == first
    assert ResumeReport.model_validate_json(first) == report
    job = build_job_report(STATUS_OK)
    assert JobReport.model_validate_json(job.to_json()) == job


def test_to_json_is_sorted_and_compact() -> None:
    text = build_resume_report(STATUS_UNREADABLE).to_json()
    assert '": ' not in text and '", ' not in text
    assert text.index('"method_note"') < text.index('"rules_version"') < text.index('"status"')
