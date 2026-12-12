"""Positions of experience sections: date headers, bullets and skill lines (AD-16).

A position starts at a header: a date range on the line itself (rule a) or on the next line
(rule b). Lines with a bullet marker are bullets; lines starting with a skill label are skill
lines. Title and company are split by the scoring rule below; the order of undecided headers
comes from a per-document vote. Nothing is guessed: a part that cannot be decided stays None.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from resume_lens.fields import dates
from resume_lens.fields.dates import Range, find_range
from resume_lens.model import Bullet, Line, Position, Section

_TITLE_COMPANY = "title-company"
_COMPANY_TITLE = "company-title"
_WORD = re.compile(r"[^\W\d_]+")


def words(text: str) -> list[str]:
    """Words of `text`, casefolded, with dots removed (so `B.S.` gives `bs`)."""
    return _WORD.findall(text.casefold().replace(".", ""))


def section_lines(lines: Sequence[Line], section: Section) -> list[Line]:
    """Non-blank lines inside the section, below its heading line, in index order."""
    inside = [
        line
        for line in lines
        if section.start <= line.index < section.end
        and line.text.strip()
        and (section.heading_line is None or line.index > section.heading_line)
    ]
    return sorted(inside, key=lambda line: line.index)


@dataclass(slots=True)
class _Draft:
    head: str
    range: Range
    bullets: list[list[Line]] = field(default_factory=list)
    skill_lines: list[int] = field(default_factory=list)


def _skill_label_pattern(cfg: dict[str, Any]) -> re.Pattern[str]:
    labels = sorted((str(label) for label in cfg["skill_line_labels"]), key=len, reverse=True)
    alternatives = "|".join(re.escape(label) for label in labels)
    return re.compile(rf"^\s*(?:{alternatives})\s*:", re.IGNORECASE)


def _remainder(text: str, found: Range) -> str:
    """The text with the date range removed, stripped."""
    return (text[: found.span_start] + " " + text[found.span_end :]).strip()


def _strip_head(text: str, cfg: dict[str, Any]) -> str:
    return text.strip(str(cfg["head_strip_chars"]))


def _header_at(
    seq: list[Line], position: int, cfg: dict[str, Any]
) -> tuple[str, Range, bool] | None:
    """(head text, date range, whether the next line was consumed) when a header starts here."""
    line = seq[position]
    max_words = int(cfg["header_max_words"])
    found = find_range(line.text)
    if found is not None:  # rule (a): the range is on the line
        remainder = _remainder(line.text, found)
        if len(remainder.split()) > max_words:
            return None
        return _strip_head(remainder, cfg), found, False
    # rule (b): the range is on the next line, which must be a plain date line
    if line.marker is not None or len(line.text.split()) > max_words:
        return None
    if position + 1 >= len(seq):
        return None
    following = seq[position + 1]
    if following.marker is not None:
        return None
    dated = find_range(following.text)
    if dated is None:
        return None
    if len(_remainder(following.text, dated).split()) > int(cfg["date_line_max_words"]):
        return None
    return _strip_head(line.text, cfg), dated, True


def _parse_section(seq: list[Line], cfg: dict[str, Any]) -> list[_Draft]:
    """Pass 1 over one experience section: headers, bullets and skill lines in order."""
    labels = _skill_label_pattern(cfg)
    drafts: list[_Draft] = []
    current: _Draft | None = None
    state = "head"
    position = 0
    while position < len(seq):
        line = seq[position]
        if labels.match(line.text):
            if current is not None:
                current.skill_lines.append(line.index)
                state = "skill"
            position += 1
            continue
        if line.marker is not None:
            if current is not None:
                current.bullets.append([line])
                state = "bullet"
            position += 1
            continue
        header = _header_at(seq, position, cfg)
        if header is not None:
            head, found, consumed_next = header
            current = _Draft(head=head, range=found)
            drafts.append(current)
            state = "head"
            position += 2 if consumed_next else 1
            continue
        if current is not None and state == "bullet" and current.bullets:
            current.bullets[-1].append(line)
        elif current is not None and state == "skill":
            current.skill_lines.append(line.index)
        position += 1
    return drafts


def _split_head(head: str, cfg: dict[str, Any]) -> tuple[str, str] | None:
    """Two non-empty parts split at the first configured separator, or None for one part."""
    strip_chars = str(cfg["head_strip_chars"])
    for separator in cfg["head_separators"]:
        found = re.search(re.escape(str(separator)), head, re.IGNORECASE)
        if found is None:
            continue
        left = head[: found.start()].strip(strip_chars)
        right = head[found.end() :].strip(strip_chars)
        if not left or not right:
            return None
        return left, right
    return None


def _side_score(part: str, cfg: dict[str, Any]) -> int:
    """Title words minus company words in a part; positive leans to a title."""
    title_words = {str(word) for word in cfg["title_words"]}
    company_words = {str(word) for word in cfg["company_words"]}
    tokens = words(part)
    return sum(token in title_words for token in tokens) - sum(
        token in company_words for token in tokens
    )


def _decided_order(parts: tuple[str, str], cfg: dict[str, Any]) -> str | None:
    left, right = _side_score(parts[0], cfg), _side_score(parts[1], cfg)
    if left > right:
        return _TITLE_COMPANY
    if right > left:
        return _COMPANY_TITLE
    return None


def _bullets(drafts_bullets: list[list[Line]]) -> tuple[Bullet, ...]:
    bullets: list[Bullet] = []
    for group in drafts_bullets:
        text = " ".join(line.text.strip() for line in group)
        if not text:
            continue
        bullets.append(
            Bullet(
                bullet_id=group[0].index,
                lines=tuple(line.index for line in group),
                text=text,
            )
        )
    return tuple(bullets)


def extract_positions(
    lines: tuple[Line, ...], sections: tuple[Section, ...], cfg: dict[str, Any]
) -> tuple[Position, ...]:
    """Positions of every experience section, in document order (AD-16, AD-19)."""
    drafts: list[_Draft] = []
    for section in sections:
        if section.kind == "experience":
            drafts.extend(_parse_section(section_lines(lines, section), cfg))

    splits = [_split_head(draft.head, cfg) if draft.head else None for draft in drafts]
    decided = [_decided_order(parts, cfg) if parts is not None else None for parts in splits]
    votes = Counter(order for order in decided if order is not None)
    if votes[_TITLE_COMPANY] > votes[_COMPANY_TITLE]:
        majority = _TITLE_COMPANY
    elif votes[_COMPANY_TITLE] > votes[_TITLE_COMPANY]:
        majority = _COMPANY_TITLE
    else:
        majority = str(cfg["default_order"])

    positions: list[Position] = []
    for draft, parts, order in zip(drafts, splits, decided, strict=True):
        title: str | None = None
        company: str | None = None
        if draft.head and parts is not None:
            resolved = order or majority
            if resolved == _TITLE_COMPANY:
                title, company = parts
            else:
                company, title = parts
        elif draft.head and _side_score(draft.head, cfg) >= 0:
            title = draft.head
        elif draft.head:
            company = draft.head
        found = draft.range
        positions.append(
            Position(
                title=title,
                company=company,
                start=found.start,
                end=found.end,
                current=found.current,
                duration_months=dates.duration_months(found.start, found.end, found.current),
                bullets=_bullets(draft.bullets),
                skill_lines=tuple(draft.skill_lines),
            )
        )
    return tuple(positions)
