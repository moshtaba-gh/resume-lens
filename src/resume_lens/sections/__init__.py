"""Section splitting and heading recognition (AD-15, AD-18). Story 3.

Heading wording and the layout cues every `Line` carries (whole line, no bullet marker, short,
not a sentence) decide what a heading is. All words, joiners and numbers come from
`[sections]` in data/rules.toml, read at call time through `resume_lens.rules`.
"""

from __future__ import annotations

import re
from typing import Any

from resume_lens import rules
from resume_lens.model import Line, Section

_HEADER = "header"


def _phrase_kinds(kinds: dict[str, list[str]]) -> dict[str, str]:
    """Map each heading phrase to its kind, in data file order."""
    mapping: dict[str, str] = {}
    for kind, phrases in kinds.items():
        for phrase in phrases:
            mapping[phrase] = kind
    return mapping


def _joiner_pattern(joiners: list[str]) -> re.Pattern[str] | None:
    """Symbol joiners match anywhere; word joiners match as whole words only."""
    alternatives: list[str] = []
    for joiner in joiners:
        escaped = re.escape(joiner)
        alternatives.append(rf"\b{escaped}\b" if joiner.isalpha() else escaped)
    if not alternatives:
        return None
    return re.compile("|".join(alternatives))


def _heading_kind(line: Line, config: dict[str, Any]) -> str | None:
    """The kind of a heading line, or None when the line is not a heading."""
    if line.marker is not None:
        return None
    text = line.text.strip()
    if not text:
        return None
    reject_final: list[str] = [str(char) for char in config["reject_final_chars"]]
    if text[-1] in reject_final:
        return None
    strip_chars = str(config["strip_chars"])
    candidate = " ".join(text.strip(strip_chars).casefold().split())
    if not candidate:
        return None
    if len(candidate.split()) > int(config["max_heading_words"]):
        return None

    phrases = _phrase_kinds(config["kinds"])
    if candidate in phrases:
        return phrases[candidate]

    pattern = _joiner_pattern([str(joiner) for joiner in config["joiners"]])
    if pattern is None:
        return None
    parts = [part.strip(strip_chars) for part in pattern.split(candidate)]
    parts = [part for part in parts if part]
    if not (2 <= len(parts) <= int(config["max_joined_parts"])):
        return None
    if not all(part in phrases for part in parts):
        return None
    return phrases[parts[0]]


def _end_index(lines: tuple[Line, ...], position: int) -> int:
    """Half-open end for the section that ends before `position` (len(lines) means the end)."""
    if position < len(lines):
        return lines[position].index
    return lines[-1].index + 1


def split_sections(lines: tuple[Line, ...]) -> tuple[Section, ...]:
    config = rules.load_rules()["sections"]
    if not lines:
        return ()

    heads: list[tuple[int, str]] = []
    for position, line in enumerate(lines):
        kind = _heading_kind(line, config)
        if kind is not None:
            heads.append((position, kind))

    sections: list[Section] = []
    first_cut = heads[0][0] if heads else len(lines)
    if first_cut > 0:
        sections.append(
            Section(
                kind=_HEADER,
                heading_line=None,
                heading_text=None,
                start=lines[0].index,
                end=_end_index(lines, first_cut),
            )
        )

    for number, (position, kind) in enumerate(heads):
        next_position = heads[number + 1][0] if number + 1 < len(heads) else len(lines)
        sections.append(
            Section(
                kind=kind,
                heading_line=lines[position].index,
                heading_text=lines[position].text,
                start=lines[position].index,
                end=_end_index(lines, next_position),
            )
        )
    return tuple(sections)
