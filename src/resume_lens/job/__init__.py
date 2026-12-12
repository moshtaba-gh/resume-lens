"""Job description keywords (AD-4, AD-5). Story 9.

Pure and deterministic. Words, cues, weights, the title bonus and the "or" gaps come from
`rules.toml` `[job]` (AD-7). Terms are found only through `Lexicon.match`, `entry` and
`is_generic`; identity is `Match.key` (AD-5). Weights are `Fraction` (AD-9).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from resume_lens import rules
from resume_lens.job.text import line_heading, split_label, trim_unit, words
from resume_lens.job.title import extract_title
from resume_lens.lexicon import Lexicon
from resume_lens.model import JobKeyword, JobResult

_LEVELS = ("required", "preferred")


@dataclass(slots=True)
class _Occurrence:
    key: str
    term: str
    canonical: str | None
    level: str
    group: int | None  # unit-local group id, before the reporting rules


@dataclass(slots=True)
class _Found:
    term: str
    canonical: str | None
    level: str
    group: int | None


def _contains(haystack: tuple[str, ...], needle: tuple[str, ...]) -> bool:
    size = len(needle)
    return size > 0 and any(
        haystack[start : start + size] == needle for start in range(len(haystack) - size + 1)
    )


def _has_cue(ws: tuple[str, ...], phrases: list[Any]) -> bool:
    return any(_contains(ws, words(str(phrase))) for phrase in phrases)


def _cue_or_section_level(rest: str, cues: dict[str, Any], section: str) -> str:
    ws = words(rest)
    if _has_cue(ws, cues["preferred"]):
        return "preferred"
    if _has_cue(ws, cues["required"]):
        return "required"
    return section


def _unit_occurrences(
    rest: str,
    level: str,
    lexicon: Lexicon,
    or_gaps: set[str],
    next_group: int,
) -> tuple[list[_Occurrence], int]:
    """Occurrences of one unit, with local group ids; returns the last group id used."""
    kept = [m for m in lexicon.match(rest) if not lexicon.is_generic(m)]
    group_ids: list[int | None] = [None] * len(kept)
    for index in range(1, len(kept)):
        gap = " ".join(rest[kept[index - 1].end : kept[index].start].casefold().split())
        if gap in or_gaps:
            if group_ids[index - 1] is None:
                next_group += 1
                group_ids[index - 1] = next_group
            group_ids[index] = group_ids[index - 1]
    found: list[_Occurrence] = []
    for match, group in zip(kept, group_ids, strict=True):
        entry = lexicon.entry(match.entry_id)
        canonical = entry.name if entry is not None else None
        found.append(_Occurrence(match.key, match.surface, canonical, level, group))
    return found, next_group


def extract_keywords(text: str, lexicon: Lexicon) -> JobResult:
    cfg: dict[str, Any] = rules.load_rules()["job"]
    level_order: list[str] = [str(level) for level in cfg["level_order"]]
    weights: dict[str, Any] = cfg["weights"]
    bonus: dict[str, Any] = cfg["title_bonus"]
    cues: dict[str, Any] = cfg["cues"]
    or_gaps = {" ".join(str(gap).casefold().split()) for gap in cfg["or_gaps"]}
    splitter = re.compile(rf"(?<=[{re.escape(str(cfg['sentence_end']))}])\s+")

    title = extract_title(text)
    title_keys = (
        {m.key for m in lexicon.match(title) if not lexicon.is_generic(m)} if title else set()
    )

    section = "unspecified"
    occurrences: list[_Occurrence] = []
    next_group = 0
    for line in text.splitlines():
        if not line.strip():
            continue
        kind = line_heading(line)
        if kind is not None:  # a heading line sets the section level and yields no keywords
            section = kind if kind in _LEVELS else "unspecified"
            continue
        for sentence in splitter.split(line):
            unit = trim_unit(sentence)
            if not unit:
                continue
            label, rest = split_label(unit)
            if label is not None:
                level = label if label in _LEVELS else "unspecified"
            else:
                level = _cue_or_section_level(rest, cues, section)
            found, next_group = _unit_occurrences(rest, level, lexicon, or_gaps, next_group)
            occurrences.extend(found)

    # Dedupe by key in order of first occurrence: strongest level, first grouped occurrence.
    merged: dict[str, _Found] = {}
    for occurrence in occurrences:
        existing = merged.get(occurrence.key)
        if existing is None:
            merged[occurrence.key] = _Found(
                occurrence.term, occurrence.canonical, occurrence.level, occurrence.group
            )
            continue
        if level_order.index(occurrence.level) < level_order.index(existing.level):
            existing.level = occurrence.level
        if existing.group is None:
            existing.group = occurrence.group
    keys = list(merged)

    # A local group is reported only when two or more distinct keywords share it.
    sizes = Counter(item.group for item in merged.values() if item.group is not None)
    reported: dict[int, int] = {}
    for key in keys:
        item = merged[key]
        if item.group is None or sizes[item.group] < 2:
            item.group = None
            continue
        if item.group not in reported:
            reported[item.group] = len(reported) + 1
        item.group = reported[item.group]

    keywords: list[JobKeyword] = []
    for key in keys:
        item = merged[key]
        weight = Fraction(int(weights[item.level]))
        if key in title_keys:
            weight += Fraction(int(bonus["numerator"]), int(bonus["denominator"]))
        keywords.append(JobKeyword(item.term, item.canonical, item.level, weight, item.group))
    return JobResult(title=title, keywords=tuple(keywords))
