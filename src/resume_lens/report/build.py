"""Internal results -> public models. Total for every status (AD-2, AD-4).

For a status other than `ok`, every other argument is ignored and the report carries only the
status, `rules_version`, `method_note` and `schema_version`.
"""

from __future__ import annotations

from typing import Any

from resume_lens import rules
from resume_lens.model import (
    STATUS_OK,
    FieldsResult,
    JobResult,
    LayoutResult,
    Position,
    ScoringResult,
    Section,
    Skill,
)
from resume_lens.report.models import (
    JobReport,
    ReportBullet,
    ReportContact,
    ReportEducation,
    ReportKeyword,
    ReportPosition,
    ReportSection,
    ReportSkill,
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
    # Scores are mapped by stories 7-8; `bullet_score` and `findability` keep their defaults.
    fields_part: dict[str, Any] = {}
    if fields is not None:
        fields_part = {
            "contact": _contact(fields),
            "positions": [_position(p, i, skills) for i, p in enumerate(fields.positions)],
            "total_experience_months": fields.total_experience_months,
            "open_ended_since": fields.open_ended_since,
            "education": [
                ReportEducation(
                    degree=e.degree,
                    field=e.field,
                    institution=e.institution,
                    start=e.start,
                    end=e.end,
                )
                for e in fields.education
            ],
        }
    return ResumeReport(
        rules_version=rules_version,
        status=status,
        method_note=method_note,
        text="\n".join(line.text for line in layout.lines),
        skills=[
            ReportSkill(
                name=s.name,
                canonical=s.canonical,
                origin=s.origin,
                positions=list(s.position_indices),
            )
            for s in skills
        ],
        warnings=[
            ReportWarning(code=w.code, page=w.page, excerpt=w.excerpt) for w in layout.warnings
        ],
        sections=[
            ReportSection(kind=s.kind, heading=s.heading_text, start=s.start, end=s.end)
            for s in sections
        ],
        **fields_part,
    )


def _contact(fields: FieldsResult) -> ReportContact | None:
    contact = fields.contact
    if contact is None:
        return None
    return ReportContact(
        name=contact.name,
        email=contact.email,
        phone=contact.phone,
        links=list(contact.links),
        location=contact.location,
    )


def _position(position: Position, index: int, skills: tuple[Skill, ...]) -> ReportPosition:
    # Report inverts the links (AD-17): a position lists the names of the skills that point at it.
    return ReportPosition(
        title=position.title,
        company=position.company,
        start=position.start,
        end=position.end,
        current=position.current,
        duration_months=position.duration_months,
        bullets=[ReportBullet(bullet_id=b.bullet_id, text=b.text) for b in position.bullets],
        skills=[s.name for s in skills if index in s.position_indices],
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
