"""Date tokens, ranges and month arithmetic (AD-19). Pure: no clock, no locale.

Months are inclusive. `YYYY-MM` is month precision, `YYYY` is year precision. Only closed
month-precision ranges add to the total; a current position is a flag, never a duration.
All patterns and month names come from `[fields.dates]` in data/rules.toml.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from resume_lens import rules
from resume_lens.model import Position

_MONTHS_PER_YEAR = 12
_PRESENT_VALUE = ""  # the value of a present word (a group name, not a date)


@dataclass(frozen=True, slots=True)
class Range:
    """A date range found in text. `span_*` are offsets of the whole range in the text."""

    span_start: int
    span_end: int
    start: str | None
    end: str | None
    current: bool


@dataclass(frozen=True, slots=True)
class _Token:
    start: int
    end: int
    value: str  # "YYYY-MM", "YYYY", or _PRESENT_VALUE for a present word

    @property
    def is_present(self) -> bool:
        return self.value == _PRESENT_VALUE


def _token_pattern(cfg: dict[str, Any]) -> re.Pattern[str]:
    year = str(cfg["year"])
    months = "|".join(sorted((str(m) for m in cfg["months"]), key=len, reverse=True))
    alternatives = [
        str(pattern).replace("{year}", year).replace("{months}", months)
        for pattern in cfg["token_patterns"]
    ]
    presents = "|".join(
        re.escape(word)
        for word in sorted((str(w) for w in cfg["present_words"]), key=len, reverse=True)
    )
    alternatives.append(rf"(?P<present>\b(?:{presents})\b)")
    return re.compile(rf"(?<!\d)(?:{'|'.join(alternatives)})(?!\d)", re.IGNORECASE)


def _token_value(match: re.Match[str], months: dict[str, Any]) -> str | None:
    """The value of one token match, or None when the token is not a valid date."""
    groups = match.groupdict()
    if groups.get("present") is not None:
        return _PRESENT_VALUE
    if groups.get("name") is not None:
        month = int(months[str(groups["name"]).casefold()])
        return f"{groups['year']}-{month:02d}"
    if groups.get("m1") is not None:
        month = int(groups["m1"])
        if not 1 <= month <= _MONTHS_PER_YEAR:
            return None
        return f"{groups['y1']}-{month:02d}"
    if groups.get("m2") is not None:
        return f"{groups['y2']}-{groups['m2']}"
    return str(groups["y3"]) if groups.get("y3") is not None else None


def _tokens(text: str) -> list[_Token]:
    cfg = rules.load_rules()["fields"]["dates"]
    months: dict[str, Any] = cfg["months"]
    tokens: list[_Token] = []
    for match in _token_pattern(cfg).finditer(text):
        value = _token_value(match, months)
        if value is not None:
            tokens.append(_Token(match.start(), match.end(), value))
    return tokens


def _separators() -> set[str]:
    cfg = rules.load_rules()["fields"]["dates"]
    return {str(sep).strip().casefold() for sep in cfg["range_separators"]}


def find_range(text: str) -> Range | None:
    """The first range in `text`: two consecutive tokens joined by a range separator."""
    separators = _separators()
    tokens = _tokens(text)
    for first, second in zip(tokens, tokens[1:], strict=False):
        if first.is_present:
            continue
        between = text[first.end : second.start].strip().casefold()
        if between not in separators:
            continue
        return Range(
            span_start=first.start,
            span_end=second.end,
            start=first.value,
            end=None if second.is_present else second.value,
            current=second.is_present,
        )
    return None


def find_single(text: str) -> tuple[int, int, str] | None:
    """First date token as (start, end, value); a present word has the empty value."""
    tokens = _tokens(text)
    if not tokens:
        return None
    first = tokens[0]
    return first.start, first.end, first.value


def _month_index(value: str) -> int | None:
    """`YYYY-MM` as an inclusive month count; `YYYY` (year precision) gives None."""
    parts = value.split("-")
    if len(parts) != 2:
        return None
    return int(parts[0]) * _MONTHS_PER_YEAR + int(parts[1]) - 1


def _sort_key(value: str) -> tuple[int, int]:
    """(year, month) for `YYYY-MM` or `YYYY`; a year alone sorts before its months."""
    parts = value.split("-")
    month = int(parts[1]) if len(parts) == 2 else 0
    return int(parts[0]), month


def duration_months(start: str | None, end: str | None, current: bool) -> int | None:
    """Inclusive months between two month-precision dates; None when not computable."""
    if current or start is None or end is None:
        return None
    start_index = _month_index(start)
    end_index = _month_index(end)
    if start_index is None or end_index is None or end_index < start_index:
        return None
    return end_index - start_index + 1


def total_experience_months(positions: Sequence[Position]) -> int | None:
    """Months covered by the closed month-precision ranges; overlaps count once."""
    spans: list[tuple[int, int]] = []
    for position in positions:
        if position.current or position.start is None or position.end is None:
            continue
        start_index = _month_index(position.start)
        end_index = _month_index(position.end)
        if start_index is None or end_index is None or end_index < start_index:
            continue
        spans.append((start_index, end_index))
    if not spans:
        return None
    spans.sort()
    total = 0
    merged_start, merged_end = spans[0]
    for start_index, end_index in spans[1:]:
        if start_index <= merged_end:
            merged_end = max(merged_end, end_index)
            continue
        total += merged_end - merged_start + 1
        merged_start, merged_end = start_index, end_index
    return total + (merged_end - merged_start + 1)


def open_ended_since(positions: Sequence[Position]) -> str | None:
    """The earliest start of a current position that has a start, as parsed."""
    starts = [p.start for p in positions if p.current and p.start is not None]
    if not starts:
        return None
    return min(starts, key=_sort_key)
