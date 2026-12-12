"""Bullet scores (story 7) and Findability (story 8, AD-9, AD-20).

Story 7 fills the bullet part only. `focus_keys`, `layout`, `sections` and `skills` are unused
until story 8 and the signature must not change (AD-13).
"""

from __future__ import annotations

from resume_lens.model import (
    FieldsResult,
    LayoutResult,
    ScoringResult,
    Section,
    Skill,
)
from resume_lens.scoring.bullets import score_bullets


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
        findability=None,  # TEMPORARY (story 8): findability is computed here by story 8; keep the bullet part unchanged  # noqa: E501
    )
