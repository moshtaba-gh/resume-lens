from __future__ import annotations

import dataclasses
from dataclasses import FrozenInstanceError
from fractions import Fraction

import pytest

from resume_lens import model
from resume_lens.model import (
    STATUS_OK,
    BBox,
    Bullet,
    BulletResult,
    Contact,
    Document,
    Education,
    FieldsResult,
    FindabilityResult,
    JobKeyword,
    JobResult,
    LayoutResult,
    LayoutWarning,
    Line,
    Paragraph,
    Position,
    ReadResult,
    Region,
    ScoringResult,
    Section,
    Skill,
    Word,
)

ALL_CLASSES = [
    BBox,
    Word,
    Paragraph,
    Region,
    Document,
    ReadResult,
    Line,
    LayoutWarning,
    LayoutResult,
    Section,
    Contact,
    Bullet,
    Position,
    Education,
    FieldsResult,
    Skill,
    BulletResult,
    FindabilityResult,
    ScoringResult,
    JobKeyword,
    JobResult,
]

BOX = BBox(0.0, 0.0, 1.0, 1.0)


def _instances() -> list[object]:
    """One valid instance of every model class, built by hand."""
    word = Word(0, "Hi", 1, BOX, None, None, False)
    return [
        BOX,
        word,
        Paragraph(0, "Hi", 1),
        Region("table", 1, (0,)),
        Document("pdf", 1),
        ReadResult(STATUS_OK, None),
        Line(0, "Hi", 1),
        LayoutWarning("two_columns", 1, None),
        LayoutResult(()),
        Section("header", None, None, 0, 1),
        Contact(None, None, None),
        Bullet(0, (0,), "Did a thing"),
        Position(None, None, None, None, False, None),
        Education(None, None, None, None, None),
        FieldsResult(),
        Skill("Python", "python", None, "found"),
        BulletResult(0, Fraction(1)),
        FindabilityResult((), Fraction(0), False, True),
        ScoringResult(),
        JobKeyword("Python", None, "required", Fraction(1), None),
        JobResult(),
    ]


@pytest.mark.parametrize("cls", ALL_CLASSES, ids=lambda c: c.__name__)
def test_every_class_is_frozen_dataclass_with_slots(cls: type) -> None:
    assert dataclasses.is_dataclass(cls)
    assert cls.__dataclass_params__.frozen is True  # type: ignore[attr-defined]
    assert hasattr(cls, "__slots__")


@pytest.mark.parametrize("inst", _instances(), ids=lambda i: type(i).__name__)
def test_instances_have_no_dict(inst: object) -> None:
    assert not hasattr(inst, "__dict__")


@pytest.mark.parametrize("inst", _instances(), ids=lambda i: type(i).__name__)
def test_assignment_raises_frozen_error(inst: object) -> None:
    first = dataclasses.fields(inst)[0].name  # type: ignore[arg-type]
    with pytest.raises(FrozenInstanceError):
        setattr(inst, first, "changed")


def test_status_constants() -> None:
    assert model.STATUS_OK == "ok"
    assert model.STATUS_NOT_ENGLISH == "not_english"
    assert model.STATUS_NO_TEXT_LAYER == "no_text_layer"
    assert model.STATUS_UNREADABLE == "unreadable"
    assert model.STATUS_TOO_LARGE == "too_large"


def test_defaults_match_the_model_table() -> None:
    assert Paragraph(0, "x", 1).style is None
    assert Paragraph(0, "x", 1).bold is False
    doc = Document("docx", 2)
    assert (doc.words, doc.paragraphs, doc.regions, doc.page_sizes) == ((), (), (), ())
    assert LayoutResult(()).warnings == () and LayoutResult(()).regions == ()
    line = Line(3, "text", 1)
    assert line.marker is None and line.bbox is None
    contact = Contact("A", None, None)
    assert contact.location is None and contact.links == ()
    assert Bullet(1, (1,), "b").lines == (1,)
    pos = Position(None, None, None, None, True, None)
    assert pos.bullets == () and pos.skill_lines == ()
    fields = FieldsResult()
    assert fields.contact is None and fields.positions == () and fields.education == ()
    assert fields.total_experience_months is None and fields.open_ended_since is None
    skill = Skill("SQL", "sql", None, "declared")
    assert skill.lines == () and skill.position_indices == ()
    assert BulletResult(0, Fraction(0)).failed_rules == ()
    assert BulletResult(0, Fraction(0)).advice == ()
    scoring = ScoringResult()
    assert scoring.bullets == () and scoring.bullet_score is None and scoring.findability is None
    job = JobResult()
    assert job.title is None and job.keywords == ()
    kw = JobKeyword("SQL", None, "preferred", Fraction(1, 2), None)
    assert kw.group is None


def test_line_and_section_can_be_built_by_hand() -> None:
    line = Line(index=0, text="Jane Doe", page=1, marker=None, bbox=BOX)
    section = Section(kind="header", heading_line=None, heading_text=None, start=0, end=2)
    assert line.text == "Jane Doe"
    assert (section.start, section.end) == (0, 2)
    assert section.heading_line is None
