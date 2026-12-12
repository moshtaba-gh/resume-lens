"""Rows and lines: group words by vertical centre, split off bullet markers (AD-14)."""

from __future__ import annotations

import re
from collections.abc import Sequence

from resume_lens import rules
from resume_lens.model import BBox, Paragraph, Word


def centre_y(word: Word) -> float:
    return (word.bbox.top + word.bbox.bottom) / 2


def centre_x(word: Word) -> float:
    return (word.bbox.x0 + word.bbox.x1) / 2


def height(word: Word) -> float:
    return word.bbox.bottom - word.bbox.top


def union(words: Sequence[Word]) -> BBox:
    return BBox(
        min(w.bbox.x0 for w in words),
        min(w.bbox.top for w in words),
        max(w.bbox.x1 for w in words),
        max(w.bbox.bottom for w in words),
    )


def group_rows(words: Sequence[Word]) -> list[list[Word]]:
    """Rows by vertical centre, each row sorted left to right.

    The anchor of a row is its first word, so a row never drifts with its members.
    """
    tolerance = rules.load_rules()["layout"]["line_center_tolerance"]
    ordered = sorted(words, key=lambda w: (centre_y(w), w.bbox.x0, w.id))
    rows: list[list[Word]] = []
    anchor: Word | None = None
    for word in ordered:
        if anchor is None or abs(centre_y(word) - centre_y(anchor)) > tolerance * max(
            height(word), height(anchor)
        ):
            rows.append([word])
            anchor = word
        else:
            rows[-1].append(word)
    return [sorted(row, key=lambda w: (w.bbox.x0, w.id)) for row in rows]


def marker_for(token: str) -> str | None:
    """The bullet glyph a token stands for, or None. Unmapped `(cid:N)` gives the default marker."""
    cfg = rules.load_rules()["layout"]
    if token in cfg["marker_glyphs"]:
        return str(token)
    if re.search(cfg["marker_cid_pattern"], token):
        return str(cfg["default_marker"])
    return None


def _clean(text: str) -> str:
    return " ".join(text.split())


def make_line(words: Sequence[Word]) -> tuple[str, str | None, BBox]:
    """(text, marker, bbox) for one PDF row. A row whose text is empty after the marker is
    removed is returned with text "" and the caller drops it."""
    marker = marker_for(words[0].text)
    rest = words[1:] if marker is not None else words
    text = _clean(" ".join(w.text for w in rest))
    return text, marker, union(words)


def docx_parts(paragraph: Paragraph) -> list[tuple[str, str | None]]:
    """(text, marker) for each non-empty line of one DOCX paragraph."""
    bullet_prefixes = rules.load_rules()["layout"]["bullet_style_prefixes"]
    default_marker = str(rules.load_rules()["layout"]["default_marker"])
    style = paragraph.style or ""
    bullet_style = any(style.startswith(prefix) for prefix in bullet_prefixes)
    parts: list[tuple[str, str | None]] = []
    first_non_empty = True
    for part in paragraph.text.split("\n"):
        tokens = part.split()
        if not tokens:
            continue
        # The style's default bullet goes on the first non-empty part only.
        marker: str | None = default_marker if first_non_empty and bullet_style else None
        first_non_empty = False
        glyph = marker_for(tokens[0])
        rest = tokens
        if glyph is not None:
            marker = marker or glyph
            rest = tokens[1:]
        text = " ".join(rest)
        if text:
            parts.append((text, marker))
    return parts
