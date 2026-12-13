"""Skill entities: one per lexicon key (AD-17). Story 6.

Matching goes through `Lexicon.match` only and identity through `lexicon.key` only (AD-5). Declared
items (skills sections, `Stack:`/`Tools:` lines) are kept even when the dictionary does not know
them. Found matches (bullets and summary) are dropped when generic.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from resume_lens import rules
from resume_lens.lexicon import Lexicon, key
from resume_lens.model import FieldsResult, Line, Section, Skill
from resume_lens.skills.declared import split_declared_line


@dataclass(frozen=True, slots=True)
class _Occurrence:
    line: int
    order: int
    declared: bool
    key: str
    name: str
    canonical: str | None


@dataclass(slots=True)
class _Accumulator:
    name: str
    declared: bool
    canonical: str | None = None
    lines: set[int] = field(default_factory=set)
    positions: set[int] = field(default_factory=set)


def _base(item: str) -> str:
    """The item without one trailing bracket group ("Python (3.11)" gives "Python")."""
    cfg = rules.load_rules()["skills"]
    opening: str = cfg["open_brackets"]
    closing: str = cfg["close_brackets"]
    if not item or item[-1] not in closing:
        return item
    opener_of = dict(zip(closing, opening, strict=True))
    stack: list[int] = []
    matched_last: int | None = None
    for index, char in enumerate(item):
        if char in opening:
            stack.append(index)
        elif char in closing and stack and item[stack[-1]] == opener_of[char]:
            popped = stack.pop()
            if index == len(item) - 1:
                matched_last = popped
    # Cut at the opener that matches the final closer ("a (b [c])" gives "a").
    if matched_last is None or matched_last <= 0:
        return item
    return item[:matched_last].rstrip() or item


def _resolve(item: str, lexicon: Lexicon) -> tuple[str, str | None]:
    """Key and canonical name of a declared item. Only a whole-item match counts (no partials)."""
    base = _base(item)
    matches = lexicon.match(base, full_names=False)  # the resume's own list: vendor optional
    if len(matches) == 1 and matches[0].start == 0 and matches[0].end == len(base):
        only = matches[0]
        entry = lexicon.entry(only.entry_id)
        return only.key, (entry.name if entry is not None else None)
    return key(base), None


def resolve_key(item: str, lexicon: Lexicon) -> str:
    """The key a skill name gets as a declared item, so a focus skill and the same skill in a
    resume's own list compare equal ("IV therapy" and its canonical "intravenous infusion")."""
    return _resolve(item, lexicon)[0]


def _declared_occurrences(
    text_of: dict[int, str], declared_lines: set[int], lexicon: Lexicon
) -> list[_Occurrence]:
    found: list[_Occurrence] = []
    for line_index in sorted(declared_lines):
        for order, item in enumerate(split_declared_line(text_of[line_index])):
            item_key, canonical = _resolve(item, lexicon)
            if not item_key:
                continue
            found.append(_Occurrence(line_index, order, True, item_key, item, canonical))
    return found


def _found_occurrences(
    text_of: dict[int, str], found_lines: set[int], lexicon: Lexicon
) -> list[_Occurrence]:
    found: list[_Occurrence] = []
    for line_index in sorted(found_lines):
        for match in lexicon.match(text_of[line_index]):
            if lexicon.is_generic(match):
                continue
            entry = lexicon.entry(match.entry_id)
            canonical = entry.name if entry is not None else None
            found.append(
                _Occurrence(line_index, match.start, False, match.key, match.surface, canonical)
            )
    return found


def extract_skills(
    lines: tuple[Line, ...],
    sections: tuple[Section, ...],
    fields: FieldsResult,
    lexicon: Lexicon,
) -> tuple[Skill, ...]:
    text_of: dict[int, str] = {line.index: line.text for line in lines}

    pos_of: dict[int, int] = {}
    bullet_lines: set[int] = set()
    for position_index, position in enumerate(fields.positions):
        for bullet in position.bullets:
            for line_index in bullet.lines:
                pos_of[line_index] = position_index
                bullet_lines.add(line_index)
        for line_index in position.skill_lines:
            pos_of[line_index] = position_index

    declared_lines: set[int] = set()
    summary_lines: set[int] = set()
    for section in sections:
        if section.kind not in ("skills", "summary"):
            continue
        covered = set(range(section.start, section.end))
        if section.heading_line is not None:
            covered.discard(section.heading_line)
        if section.kind == "skills":
            declared_lines |= covered
        else:
            summary_lines |= covered
    for position in fields.positions:
        declared_lines.update(position.skill_lines)
    declared_lines = {index for index in declared_lines if index in text_of}

    found_lines = {index for index in bullet_lines | summary_lines if index in text_of}
    found_lines -= declared_lines

    occurrences = _declared_occurrences(text_of, declared_lines, lexicon)
    occurrences += _found_occurrences(text_of, found_lines, lexicon)
    occurrences.sort(key=lambda o: (o.line, o.order))

    accumulators: dict[str, _Accumulator] = {}
    for occurrence in occurrences:
        acc = accumulators.get(occurrence.key)
        if acc is None:
            acc = _Accumulator(name=occurrence.name, declared=occurrence.declared)
            accumulators[occurrence.key] = acc
        elif occurrence.declared and not acc.declared:
            acc.name = occurrence.name  # declared wording wins over an earlier found surface
            acc.declared = True
        if acc.canonical is None and occurrence.canonical is not None:
            acc.canonical = occurrence.canonical
        acc.lines.add(occurrence.line)
        if occurrence.line in pos_of:
            acc.positions.add(pos_of[occurrence.line])

    return tuple(
        Skill(
            name=acc.name,
            key=key,
            canonical=acc.canonical,
            origin="declared" if acc.declared else "found",
            lines=tuple(sorted(acc.lines)),
            position_indices=tuple(sorted(acc.positions)),
        )
        for key, acc in accumulators.items()
    )
