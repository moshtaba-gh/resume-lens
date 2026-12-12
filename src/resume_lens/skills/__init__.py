"""Skill entities: one per lexicon key (AD-17). Story 6."""

from __future__ import annotations

from resume_lens.lexicon import Lexicon
from resume_lens.model import FieldsResult, Line, Section, Skill


def extract_skills(
    lines: tuple[Line, ...],
    sections: tuple[Section, ...],
    fields: FieldsResult,
    lexicon: Lexicon,
) -> tuple[Skill, ...]:
    raise NotImplementedError("story 6")
