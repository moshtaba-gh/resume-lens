"""Mapping of FieldsResult into the resume report (story 4, report/build.py)."""

from __future__ import annotations

import json
from fractions import Fraction
from typing import Any

import pytest

from resume_lens.model import (
    STATUS_NOT_ENGLISH,
    STATUS_OK,
    Bullet,
    BulletResult,
    Contact,
    Education,
    FieldsResult,
    LayoutResult,
    Line,
    Position,
    ScoringResult,
    Section,
    Skill,
)
from resume_lens.report import build_resume_report
from resume_lens.report.schema import resume_report_schema
from tests.test_schema import _validator


def _fields() -> FieldsResult:
    bullet = Bullet(bullet_id=8, lines=(8, 9), text="Assess patients and escalate early.")
    position = Position(
        title="Registered Nurse",
        company="Lakeside Medical Center",
        start="2021-04",
        end=None,
        current=True,
        duration_months=None,
        bullets=(bullet,),
        skill_lines=(10,),
    )
    past = Position(
        title="Staff Nurse",
        company="Harbor Community Hospital",
        start="2019-01",
        end="2021-03",
        current=False,
        duration_months=27,
    )
    return FieldsResult(
        contact=Contact(
            name="Jordan Example",
            email="jordan.example@example.com",
            phone="555-0100",
            location="Riverton",
            links=("linkedin.com/in/jordan-example",),
        ),
        positions=(position, past),
        education=(
            Education(
                degree="Bachelor of Science",
                field="Nursing",
                institution="Northfield State College",
                start="2011",
                end="2015",
            ),
        ),
        total_experience_months=27,
        open_ended_since="2021-04",
    )


def _layout() -> LayoutResult:
    lines = (Line(index=0, text="Jordan Example", page=1), Line(index=1, text="Summary", page=1))
    return LayoutResult(lines=lines)


def _sections() -> tuple[Section, ...]:
    return (Section(kind="header", heading_line=None, heading_text=None, start=0, end=1),)


def test_fields_are_mapped_into_the_report() -> None:
    report = build_resume_report(
        STATUS_OK, layout=_layout(), sections=_sections(), fields=_fields()
    )
    assert report.contact is not None
    assert report.contact.name == "Jordan Example"
    assert report.contact.links == ["linkedin.com/in/jordan-example"]
    assert report.contact.location == "Riverton"
    assert [(p.title, p.company, p.current) for p in report.positions] == [
        ("Registered Nurse", "Lakeside Medical Center", True),
        ("Staff Nurse", "Harbor Community Hospital", False),
    ]
    first = report.positions[0]
    assert first.skills == []
    assert [(b.bullet_id, b.text, b.score, b.failed_rules, b.advice) for b in first.bullets] == [
        (8, "Assess patients and escalate early.", None, [], [])
    ]
    assert report.positions[1].duration_months == 27
    assert [(e.degree, e.field, e.start, e.end) for e in report.education] == [
        ("Bachelor of Science", "Nursing", "2011", "2015")
    ]
    assert report.total_experience_months == 27
    assert report.open_ended_since == "2021-04"


def test_fields_none_keeps_the_defaults() -> None:
    report = build_resume_report(STATUS_OK, layout=_layout(), sections=_sections(), fields=None)
    assert report.contact is None
    assert report.positions == []
    assert report.education == []
    assert report.total_experience_months is None
    assert report.open_ended_since is None


def test_a_contact_that_is_none_maps_to_none() -> None:
    report = build_resume_report(STATUS_OK, layout=_layout(), fields=FieldsResult())
    assert report.contact is None


@pytest.mark.parametrize("status", [STATUS_NOT_ENGLISH, "unreadable", "too_large"])
def test_non_ok_status_ignores_fields(status: str) -> None:
    report = build_resume_report(status, layout=_layout(), sections=_sections(), fields=_fields())
    assert report.contact is None
    assert report.positions == []
    assert report.education == []


def test_the_report_with_fields_validates_against_the_committed_schema() -> None:
    report = build_resume_report(
        STATUS_OK, layout=_layout(), sections=_sections(), fields=_fields()
    )
    instance: dict[str, Any] = json.loads(report.to_json())
    _validator(resume_report_schema()).validate(instance)


def _skills() -> tuple[Skill, ...]:
    return (
        Skill("Python", "python", "Python", "declared", (3, 5), (0, 1)),
        Skill("Kafka", "kafka", "Kafka", "found", (5,), (0,)),
        Skill("Foo", "foo", None, "declared", (30,), ()),
    )


def test_skills_are_mapped_in_order_and_positions_are_inverted() -> None:
    report = build_resume_report(
        STATUS_OK, layout=_layout(), sections=_sections(), fields=_fields(), skills=_skills()
    )
    assert [(s.name, s.canonical, s.origin, s.positions) for s in report.skills] == [
        ("Python", "Python", "declared", [0, 1]),
        ("Kafka", "Kafka", "found", [0]),
        ("Foo", None, "declared", []),
    ]
    assert report.positions[0].skills == ["Python", "Kafka"]
    assert report.positions[1].skills == ["Python"]


def test_the_report_with_skills_validates_against_the_committed_schema() -> None:
    report = build_resume_report(
        STATUS_OK, layout=_layout(), sections=_sections(), fields=_fields(), skills=_skills()
    )
    instance: dict[str, Any] = json.loads(report.to_json())
    _validator(resume_report_schema()).validate(instance)


def test_no_skills_leaves_skill_lists_empty() -> None:
    report = build_resume_report(
        STATUS_OK, layout=_layout(), sections=_sections(), fields=_fields(), skills=()
    )
    assert report.skills == []
    assert [p.skills for p in report.positions] == [[], []]


@pytest.mark.parametrize("status", [STATUS_NOT_ENGLISH, "unreadable", "too_large"])
def test_non_ok_status_ignores_skills(status: str) -> None:
    report = build_resume_report(
        status, layout=_layout(), sections=_sections(), fields=_fields(), skills=_skills()
    )
    assert report.skills == []


def _bullet_id() -> int:
    return _fields().positions[0].bullets[0].bullet_id


def test_bullet_scores_are_mapped_by_bullet_id() -> None:
    scoring = ScoringResult(
        bullets=(
            BulletResult(
                bullet_id=_bullet_id(),
                score=Fraction(245, 4),
                failed_rules=("quantity", "method"),
                advice=("exclamation_mark",),
            ),
        ),
        bullet_score=Fraction(475, 7),
    )
    report = build_resume_report(
        STATUS_OK, layout=_layout(), sections=_sections(), fields=_fields(), scoring=scoring
    )
    bullet = report.positions[0].bullets[0]
    assert bullet.score == 61.3
    assert bullet.failed_rules == ["quantity", "method"]
    assert bullet.advice == ["exclamation_mark"]
    assert report.bullet_score == 67.9
    assert report.findability is None
    instance: dict[str, Any] = json.loads(report.to_json())
    _validator(resume_report_schema()).validate(instance)


def test_a_bullet_without_a_result_keeps_the_defaults() -> None:
    scoring = ScoringResult(bullets=(), bullet_score=Fraction(475, 7))
    report = build_resume_report(
        STATUS_OK, layout=_layout(), sections=_sections(), fields=_fields(), scoring=scoring
    )
    bullet = report.positions[0].bullets[0]
    assert bullet.score is None
    assert bullet.failed_rules == []
    assert bullet.advice == []
    assert report.bullet_score == 67.9


@pytest.mark.parametrize(
    ("value", "expected"),
    [(Fraction(1, 20), 0.1), (Fraction(1, 25), 0.0), (Fraction(100), 100.0)],
)
def test_scores_round_half_up_to_one_decimal(value: Fraction, expected: float) -> None:
    scoring = ScoringResult(
        bullets=(BulletResult(bullet_id=_bullet_id(), score=value),),
        bullet_score=value,
    )
    report = build_resume_report(
        STATUS_OK, layout=_layout(), sections=_sections(), fields=_fields(), scoring=scoring
    )
    assert report.positions[0].bullets[0].score == expected
    assert report.bullet_score == expected


def test_no_scoring_leaves_bullet_scores_empty() -> None:
    report = build_resume_report(
        STATUS_OK, layout=_layout(), sections=_sections(), fields=_fields(), scoring=None
    )
    assert report.bullet_score is None
    assert report.positions[0].bullets[0].score is None


@pytest.mark.parametrize("status", [STATUS_NOT_ENGLISH, "unreadable", "too_large"])
def test_non_ok_status_ignores_scoring(status: str) -> None:
    scoring = ScoringResult(bullets=(), bullet_score=Fraction(100))
    report = build_resume_report(
        status, layout=_layout(), sections=_sections(), fields=_fields(), scoring=scoring
    )
    assert report.bullet_score is None
    assert report.positions == []
