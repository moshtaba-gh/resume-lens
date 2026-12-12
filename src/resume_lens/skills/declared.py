"""Split one declared skills line into skill items (story 6, dictionary-and-data.md).

Every separator, glyph, label word and length limit is rules data under `[skills]` (AD-7).
"""

from __future__ import annotations

from typing import Any

from resume_lens import rules


def _separator_length(
    text: str, index: int, spaced: tuple[str, ...], single: tuple[str, ...]
) -> int:
    """Length of the separator starting at `index`, or 0. Spaced separators are checked first."""
    for separator in (*spaced, *single):
        if separator and text.startswith(separator, index):
            return len(separator)
    return 0


def _scan(text: str, cfg: dict[str, Any], track: bool) -> tuple[list[str], str, list[int]]:
    """Split on separators outside brackets.

    Returns the completed items, the open buffer, and the positions of openers still unmatched at
    the end. With `track` False, brackets are plain characters and every separator splits.
    """
    spaced: tuple[str, ...] = tuple(cfg["spaced_separators"])
    single: tuple[str, ...] = tuple(cfg["separators"])
    opening: str = cfg["open_brackets"]
    closing: str = cfg["close_brackets"]
    flushed: list[str] = []
    buffer: list[str] = []
    stack: list[int] = []
    index = 0
    while index < len(text):
        if not stack:
            step = _separator_length(text, index, spaced, single)
            if step:
                flushed.append("".join(buffer))
                buffer = []
                index += step
                continue
        char = text[index]
        if track and char in opening:
            stack.append(index)
        elif track and char in closing and stack:
            stack.pop()
        buffer.append(char)
        index += 1
    return flushed, "".join(buffer), stack


def _raw_items(text: str, cfg: dict[str, Any]) -> list[str]:
    """Split on separators that sit outside brackets. Brackets restart at depth 0 for each call.

    An opener that is never closed would hide every later separator. From the first such opener
    on, the text is split again with brackets off; the items before it are unchanged. So
    "Python (3.x, Go, Rust" gives "Python (3.x", "Go", "Rust".
    """
    flushed, buffer, stack = _scan(text, cfg, track=True)
    if not stack:
        return [*flushed, buffer]
    unmatched = stack[0]
    before_flushed, before_buffer, _ = _scan(text[:unmatched], cfg, track=True)
    rest_flushed, rest_buffer, _ = _scan(text[unmatched:], cfg, track=False)
    pieces = [*rest_flushed, rest_buffer]
    return [*before_flushed, before_buffer + pieces[0], *pieces[1:]]


def _drop_label(item: str, cfg: dict[str, Any]) -> str:
    """A short phrase before the label separator is a category: drop it and the separator."""
    label: str = cfg["label_separator"]
    if label not in item:
        return item
    head, _, rest = item.partition(label)
    brackets = f"{cfg['open_brackets']}{cfg['close_brackets']}"
    if any(char in brackets for char in head):
        return item
    if 1 <= len(head.split()) <= int(cfg["label_max_words"]):
        return rest
    return item


def _clean(raw: str, cfg: dict[str, Any]) -> str:
    item = _drop_label(raw, cfg)
    item = " ".join(item.split())
    item = item.lstrip(str(cfg["strip_leading"]))
    item = item.rstrip(str(cfg["strip_trailing"]))
    return item.strip()


def _keep(item: str, cfg: dict[str, Any]) -> bool:
    if not item or not any(char.isalnum() for char in item):
        return False
    return len(item.split()) <= int(cfg["max_item_words"])


def split_declared_line(text: str) -> tuple[str, ...]:
    """The skill items of one declared line, in order. Duplicates are kept (see extract_skills)."""
    cfg: dict[str, Any] = rules.load_rules()["skills"]
    cleaned = (_clean(raw, cfg) for raw in _raw_items(text, cfg))
    return tuple(item for item in cleaned if _keep(item, cfg))
