"""Findability score (story 8, AD-7, AD-9, AD-18, AD-20). Exact `Fraction` arithmetic only.

Every point value, heading kind, penalty and the rescale target lives in rules.toml under
[scoring.findability] (AD-7). Headings come from `Section` objects only (AD-18): this module never
re-detects headings, columns, tables, contact fields or skills.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Any

from resume_lens import rules
from resume_lens.model import (
    Contact,
    FindabilityResult,
    LayoutResult,
    Section,
    Skill,
)

FOCUS_PART = "focus_skills"


def score_findability(
    layout: LayoutResult,
    sections: tuple[Section, ...],
    contact: Contact | None,
    skills: tuple[Skill, ...],
    focus_keys: tuple[str, ...],
) -> FindabilityResult:
    cfg: dict[str, Any] = rules.load_rules()["scoring"]["findability"]
    points: dict[str, int] = cfg["points"]
    focus_provided = bool(focus_keys)

    values: dict[str, Fraction] = {
        "headings": _headings(sections, cfg, points),
        "reading_order": _reading_order(layout, cfg, points),
        "contact": _contact(contact, cfg),
    }
    if focus_provided:
        values[FOCUS_PART] = _focus_skills(skills, focus_keys, points)

    part_names: list[str] = [name for name in cfg["parts"] if focus_provided or name != FOCUS_PART]
    scale = Fraction(1) if focus_provided else _rescale_factor(cfg, points)
    parts = tuple((name, values[name] * scale) for name in part_names)
    total: Fraction = sum((value for _, value in parts), Fraction(0))
    return FindabilityResult(
        parts=parts,
        total=total,
        focus_skills_provided=focus_provided,
        rescaled=not focus_provided,
    )


def _headings(
    sections: tuple[Section, ...], cfg: dict[str, Any], points: dict[str, int]
) -> Fraction:
    heading_kinds: list[str] = cfg["heading_kinds"]
    per_kind = Fraction(points["headings"], len(heading_kinds))
    kinds = {section.kind for section in sections if section.heading_line is not None}
    return per_kind * sum(1 for kind in heading_kinds if kind in kinds)


def _reading_order(layout: LayoutResult, cfg: dict[str, Any], points: dict[str, int]) -> Fraction:
    penalties: dict[str, int] = cfg["reading_order_penalties"]
    codes = {warning.code for warning in layout.warnings}
    penalty = sum(
        (Fraction(value) for code, value in penalties.items() if code in codes),
        Fraction(0),
    )
    return max(Fraction(points["reading_order"]) - penalty, Fraction(0))


def _contact(contact: Contact | None, cfg: dict[str, Any]) -> Fraction:
    if contact is None:
        return Fraction(0)
    weights: dict[str, int] = cfg["contact_points"]
    value = Fraction(0)
    if contact.email:
        value += weights["email"]
    if contact.phone:
        value += weights["phone"]
    if contact.links:
        value += weights["link"]
    if contact.name:
        value += weights["name"]
    return value


def _focus_skills(
    skills: tuple[Skill, ...], focus_keys: tuple[str, ...], points: dict[str, int]
) -> Fraction:
    have = {skill.key for skill in skills}
    matched = sum(1 for key in focus_keys if key in have)
    return Fraction(points[FOCUS_PART]) * matched / len(focus_keys)


def _rescale_factor(cfg: dict[str, Any], points: dict[str, int]) -> Fraction:
    remaining = sum(points[name] for name in cfg["parts"] if name != FOCUS_PART)
    return Fraction(cfg["rescale_to"], remaining)
