"""Internal results -> public models. Total for every status (AD-2, AD-4).

For a status other than `ok`, every other argument is ignored and the report carries only the
status, `rules_version`, `method_note` and `schema_version`.
"""

from __future__ import annotations

from resume_lens import rules
from resume_lens.model import (
    STATUS_OK,
    FieldsResult,
    JobResult,
    LayoutResult,
    ScoringResult,
    Section,
    Skill,
)
from resume_lens.report.models import (
    JobReport,
    ReportKeyword,
    ReportSection,
    ReportWarning,
    ResumeReport,
)


def build_resume_report(
    status: str,
    layout: LayoutResult | None = None,
    sections: tuple[Section, ...] = (),
    fields: FieldsResult | None = None,
    skills: tuple[Skill, ...] = (),
    scoring: ScoringResult | None = None,
) -> ResumeReport:
    rules_version = rules.rules_version()
    method_note = rules.method_note()
    if status != STATUS_OK or layout is None:
        return ResumeReport(rules_version=rules_version, status=status, method_note=method_note)
    # Contact, positions, skills and scores are mapped by stories 4-8.
    return ResumeReport(
        rules_version=rules_version,
        status=status,
        method_note=method_note,
        text="\n".join(line.text for line in layout.lines),
        warnings=[
            ReportWarning(code=w.code, page=w.page, excerpt=w.excerpt) for w in layout.warnings
        ],
        sections=[
            ReportSection(kind=s.kind, heading=s.heading_text, start=s.start, end=s.end)
            for s in sections
        ],
    )


def build_job_report(status: str, result: JobResult | None = None) -> JobReport:
    rules_version = rules.rules_version()
    method_note = rules.method_note()
    if status != STATUS_OK or result is None:
        return JobReport(rules_version=rules_version, status=status, method_note=method_note)
    return JobReport(
        rules_version=rules_version,
        status=status,
        method_note=method_note,
        title=result.title,
        keywords=[
            ReportKeyword(
                term=k.term,
                canonical=k.canonical,
                level=k.level,
                weight=float(k.weight),
                group=k.group,
            )
            for k in result.keywords
        ],
    )
