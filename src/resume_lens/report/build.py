"""Internal results -> public models. Total for every status (AD-2, AD-4).

For a status other than `ok`, every other argument is ignored and the report carries only the
status, `rules_version`, `method_note` and `schema_version`.
"""

from __future__ import annotations

import math
from fractions import Fraction
from typing import Any

from resume_lens import rules
from resume_lens.model import (
    STATUS_OK,
    Bullet,
    BulletResult,
    FieldsResult,
    FindabilityResult,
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
    ReportFindability,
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
    # Bullets, `bullet_score` (story 7) and `findability` (story 8) are mapped from `scoring`.
    results = {r.bullet_id: r for r in scoring.bullets} if scoring is not None else {}
    bullet_score = (
        _round1(scoring.bullet_score)
        if scoring is not None and scoring.bullet_score is not None
        else None
    )
    fields_part: dict[str, Any] = {}
    if fields is not None:
        fields_part = {
            "contact": _contact(fields),
            "positions": [_position(p, i, skills, results) for i, p in enumerate(fields.positions)],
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
        bullet_score=bullet_score,
        findability=_findability(scoring.findability if scoring is not None else None),
        **fields_part,
    )


def _tenths(value: Fraction) -> int:
    """HALF_UP to tenths as an integer (AD-9): exact, no float noise."""
    return math.floor(value * 10 + Fraction(1, 2))


def _round1(value: Fraction) -> float:
    """HALF_UP to one decimal place (AD-9): floats appear only here."""
    return _tenths(value) / 10


def _findability(result: FindabilityResult | None) -> ReportFindability | None:
    """`total` is the exact total rounded HALF_UP and equals the sum of the rounded parts (AD-9)."""
    if result is None:
        return None
    tenths = _apportion_tenths(result.parts)
    return ReportFindability(
        total=sum(tenths.values()) / 10,
        parts={name: t / 10 for name, t in tenths.items()},
        focus_skills_provided=result.focus_skills_provided,
        rescaled=result.rescaled,
    )


def _apportion_tenths(parts: tuple[tuple[str, Fraction], ...]) -> dict[str, int]:
    """Round parts to tenths so they sum to the exact total rounded HALF_UP (AD-9).

    Rounding each part on its own can sum past the true total (37.5 + 43.8 + 18.8 = 100.1).
    Each part starts at its floor; the tenths still owed go one each to the parts with the
    largest remainders, ties broken by part order, so the result is deterministic.
    """
    scaled = [(name, value * 10) for name, value in parts]
    tenths = {name: math.floor(value) for name, value in scaled}
    owed = _tenths(sum((value for _, value in parts), Fraction(0))) - sum(tenths.values())
    by_remainder = sorted(
        range(len(scaled)), key=lambda i: (-(scaled[i][1] - math.floor(scaled[i][1])), i)
    )
    for i in by_remainder[:owed]:
        tenths[scaled[i][0]] += 1
    return tenths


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


def _position(
    position: Position,
    index: int,
    skills: tuple[Skill, ...],
    results: dict[int, BulletResult],
) -> ReportPosition:
    # Report inverts the links (AD-17): a position lists the names of the skills that point at it.
    return ReportPosition(
        title=position.title,
        company=position.company,
        start=position.start,
        end=position.end,
        current=position.current,
        duration_months=position.duration_months,
        bullets=[_bullet(b, results) for b in position.bullets],
        skills=[s.name for s in skills if index in s.position_indices],
    )


def _bullet(bullet: Bullet, results: dict[int, BulletResult]) -> ReportBullet:
    # Joined by bullet_id (AD-16); a bullet without a result keeps the defaults.
    result = results.get(bullet.bullet_id)
    if result is None:
        return ReportBullet(bullet_id=bullet.bullet_id, text=bullet.text)
    return ReportBullet(
        bullet_id=bullet.bullet_id,
        text=bullet.text,
        score=_round1(result.score),
        failed_rules=list(result.failed_rules),
        advice=list(result.advice),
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
