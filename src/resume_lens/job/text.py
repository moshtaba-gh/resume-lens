"""Text helpers for job descriptions (story 9).

Every word list, separator and limit is read from `rules.toml` `[job]` (and `[sections.kinds]`)
inside the functions, through `rules.load_rules()` (AD-7). Imports only the standard library
and `resume_lens.rules`.
"""

from __future__ import annotations

import re
from typing import Any

from resume_lens import rules

_WORD = re.compile(r"[a-z0-9]+")


def words(text: str) -> tuple[str, ...]:
    """Lower-case word tokens; apostrophes dropped, so "nice-to-have" equals "Nice to have"."""
    cleaned = text.casefold().replace("'", "").replace("’", "")
    return tuple(_WORD.findall(cleaned))


def _heading_table() -> dict[tuple[str, ...], str]:
    """Phrase -> "required" | "preferred" | "neutral". Job lists override resume kinds."""
    rule_data = rules.load_rules()
    table: dict[tuple[str, ...], str] = {}
    for phrases in rule_data["sections"]["kinds"].values():
        for phrase in phrases:
            table[words(phrase)] = "neutral"
    headings: dict[str, Any] = rule_data["job"]["headings"]
    for kind in ("neutral", "preferred", "required"):
        for phrase in headings[kind]:
            table[words(phrase)] = kind
    return table


def trim_unit(text: str) -> str:
    """Whitespace and bullets removed: lead_strip_chars on the left, trail on the right."""
    cfg: dict[str, Any] = rules.load_rules()["job"]
    lead: str = cfg["lead_strip_chars"]
    trail: str = cfg["trail_strip_chars"]
    return text.strip().lstrip(lead).rstrip(trail).strip()


def line_heading(line: str) -> str | None:
    """The section level a whole line sets, or None when the line is not a heading."""
    cfg: dict[str, Any] = rules.load_rules()["job"]
    separator: str = cfg["label_separator"]
    text = trim_unit(line)
    if text.endswith(separator):
        text = text[: -len(separator)]
    text = trim_unit(text)
    found = words(text)
    if not found or len(found) > int(cfg["heading_max_words"]):
        return None
    return _heading_table().get(found)


def split_label(sentence: str) -> tuple[str | None, str]:
    """`(kind, rest)` for a "<heading>: <rest>" sentence, else `(None, sentence)`."""
    cfg: dict[str, Any] = rules.load_rules()["job"]
    index = sentence.find(str(cfg["label_separator"]))
    if index <= 0:
        return None, sentence
    found = words(sentence[:index])
    if not found or len(found) > int(cfg["heading_max_words"]):
        return None, sentence
    kind = _heading_table().get(found)
    if kind is None:
        return None, sentence
    return kind, sentence[index + 1 :]
