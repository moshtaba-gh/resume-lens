"""Education entries from education sections (AD-16). Data-driven: see `[fields.education]`."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from resume_lens.fields import dates
from resume_lens.fields.positions import section_lines, words
from resume_lens.model import Education, Line, Section


@dataclass(slots=True)
class _Draft:
    degree: str | None = None
    field: str | None = None
    institution: str | None = None
    start: str | None = None
    end: str | None = None
    has_dates: bool = False

    @property
    def is_entry(self) -> bool:
        return self.degree is not None or self.institution is not None


def _flush(entries: list[Education], draft: _Draft | None) -> None:
    if draft is not None and draft.is_entry:
        entries.append(
            Education(
                degree=draft.degree,
                field=draft.field,
                institution=draft.institution,
                start=draft.start,
                end=draft.end,
            )
        )


def _split_degree(part: str, cfg: dict[str, Any]) -> tuple[str, str | None]:
    """(degree, field) of a degree part: a parenthesised field, else the first ` in ` split."""
    paren = re.match(str(cfg["field_paren_pattern"]), part)
    if paren is not None:
        return paren.group("degree").strip(), paren.group("field").strip()
    lowered = part.casefold()
    for separator in cfg["field_separators"]:
        at = lowered.find(str(separator).casefold())
        if at >= 0:
            degree = part[:at].strip()
            field = part[at + len(str(separator)) :].strip()
            return degree, field or None
    return part, None


def _without_empty_brackets(text: str, cfg: dict[str, Any]) -> str:
    """Text with empty brackets (left by a removed date) dropped and spaces normalised."""
    cleaned = re.sub(str(cfg["empty_brackets_pattern"]), " ", text)
    return " ".join(cleaned.split())


def _dates_on(text: str, cfg: dict[str, Any]) -> tuple[str | None, str | None, str] | None:
    """(start, end, text without its date) for a line; None when the line has no date token."""
    found = dates.find_range(text)
    if found is not None:
        rest = text[: found.span_start] + " " + text[found.span_end :]
        return found.start, found.end, _without_empty_brackets(rest, cfg)
    single = dates.find_single(text)
    if single is None:
        return None
    begin, finish, value = single
    rest = text[:begin] + " " + text[finish:]
    return None, (value or None), _without_empty_brackets(rest, cfg)


def _parse_section(seq: list[Line], cfg: dict[str, Any]) -> list[Education]:
    part_separators = [re.escape(str(sep)) for sep in cfg["part_separators"]]
    strip_chars = str(cfg["strip_chars"])
    degree_words = {str(word) for word in cfg["degree_words"]}
    institution_words = {str(word) for word in cfg["institution_words"]}
    entries: list[Education] = []
    current: _Draft | None = None

    for line in seq:
        if line.marker is not None:
            continue
        text = line.text
        date_info = _dates_on(text, cfg)
        rest = text
        start: str | None = None
        end: str | None = None
        if date_info is not None:
            start, end, rest = date_info

        parts = [part.strip(strip_chars) for part in re.split("|".join(part_separators), rest)]
        for part in (part for part in parts if part):
            tokens = set(words(part))
            if tokens & degree_words:
                if current is not None and current.degree is not None:
                    _flush(entries, current)
                    current = None
                if current is None:
                    current = _Draft()
                current.degree, current.field = _split_degree(part, cfg)
            elif tokens & institution_words:
                if current is not None and current.institution is not None:
                    _flush(entries, current)
                    current = None
                if current is None:
                    current = _Draft()
                current.institution = part

        if date_info is not None:
            if current is not None and current.has_dates:
                _flush(entries, current)
                current = None
            if current is None:
                current = _Draft()
            current.start, current.end, current.has_dates = start, end, True

    _flush(entries, current)
    return entries


def extract_education(
    lines: tuple[Line, ...], sections: tuple[Section, ...], cfg: dict[str, Any]
) -> tuple[Education, ...]:
    """Education entries of every education section, in document order."""
    entries: list[Education] = []
    for section in sections:
        if section.kind == "education":
            entries.extend(_parse_section(section_lines(lines, section), cfg))
    return tuple(entries)
