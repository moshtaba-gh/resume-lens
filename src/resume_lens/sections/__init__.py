"""Section splitting and heading recognition (AD-15, AD-18). Story 3."""

from __future__ import annotations

from resume_lens.model import Line, Section


def split_sections(lines: tuple[Line, ...]) -> tuple[Section, ...]:
    raise NotImplementedError("story 3")
