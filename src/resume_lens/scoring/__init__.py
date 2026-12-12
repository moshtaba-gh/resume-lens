"""Bullet scores and Findability (AD-9, AD-16, AD-20). Stories 7 and 8."""

from __future__ import annotations

from resume_lens.model import (
    FieldsResult,
    LayoutResult,
    ScoringResult,
    Section,
    Skill,
)


def score(
    layout: LayoutResult,
    sections: tuple[Section, ...],
    fields: FieldsResult,
    skills: tuple[Skill, ...],
    focus_keys: tuple[str, ...],
) -> ScoringResult:
    raise NotImplementedError("story 7")
