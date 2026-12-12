"""Bullet scores (story 7) and Findability (story 8, AD-9, AD-20)."""

from __future__ import annotations

from resume_lens.model import (
    FieldsResult,
    LayoutResult,
    ScoringResult,
    Section,
    Skill,
)
from resume_lens.scoring.bullets import score_bullets
from resume_lens.scoring.findability import score_findability


def score(
    layout: LayoutResult,
    sections: tuple[Section, ...],
    fields: FieldsResult,
    skills: tuple[Skill, ...],
    focus_keys: tuple[str, ...],
) -> ScoringResult:
    bullets, bullet_score = score_bullets(fields.positions)
    return ScoringResult(
        bullets=bullets,
        bullet_score=bullet_score,
        findability=score_findability(layout, sections, fields.contact, skills, focus_keys),
    )
