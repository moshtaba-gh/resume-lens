"""Column detection on one PDF page: segments, gutter scan, zones and the mixed-line share."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from resume_lens import rules
from resume_lens.layout.lines import centre_x, centre_y, group_rows, height, union
from resume_lens.model import BBox, Word


@dataclass(frozen=True, slots=True)
class ColumnSplit:
    gutter: float
    bands: tuple[tuple[float, float], ...]  # qualifying free bands, sorted by top


def _size(word: Word) -> float:
    return word.size if word.size is not None else height(word)


def segments(words: Sequence[Word]) -> list[BBox]:
    """Boxes: within each row, a horizontal gap wider than the font allows splits the row."""
    gap_factor = rules.load_rules()["layout"]["segment_gap_factor"]
    boxes: list[BBox] = []
    for row in group_rows(words):
        current = [row[0]]
        for prev, nxt in zip(row, row[1:], strict=False):
            if nxt.bbox.x0 - prev.bbox.x1 > gap_factor * max(_size(prev), _size(nxt)):
                boxes.append(union(current))
                current = [nxt]
            else:
                current.append(nxt)
        boxes.append(union(current))
    return boxes


def _free_bands(crossing: Sequence[BBox], page_height: float) -> list[tuple[float, float]]:
    merged: list[list[float]] = []
    for box in sorted(crossing, key=lambda b: b.top):
        if merged and box.top <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], box.bottom)
        else:
            merged.append([box.top, box.bottom])
    points = [0.0]
    for top, bottom in merged:
        points.extend((top, bottom))
    points.append(page_height)
    return [(points[i], points[i + 1]) for i in range(0, len(points) - 1, 2)]


def _is_flush_right(right: Sequence[BBox], page_width: float, cfg: dict[str, Any]) -> bool:
    max_width = cfg["flush_right_max_width_share"] * page_width
    if not all(b.x1 - b.x0 < max_width for b in right):
        return False
    ends = sorted(b.x1 for b in right)
    median = ends[len(ends) // 2]
    close = sum(1 for end in ends if abs(end - median) <= cfg["flush_right_tolerance"])
    return bool(close >= cfg["flush_right_share"] * len(ends))


def _qualifying_bands(
    boxes: Sequence[BBox], gutter: float, page_width: float, page_height: float
) -> list[tuple[float, float, list[BBox], list[BBox]]]:
    cfg = rules.load_rules()["layout"]["columns"]
    eps = rules.load_rules()["layout"]["epsilon"]
    crossing = [b for b in boxes if b.x0 < gutter < b.x1]
    plain = [b for b in boxes if not (b.x0 < gutter < b.x1)]
    qualifying: list[tuple[float, float, list[BBox], list[BBox]]] = []
    for top, bottom in _free_bands(crossing, page_height):
        inside = [b for b in plain if b.top >= top - eps and b.bottom <= bottom + eps]
        left = [b for b in inside if b.x1 <= gutter]
        right = [b for b in inside if b.x0 >= gutter]
        if len(left) < cfg["min_boxes_per_side"] or len(right) < cfg["min_boxes_per_side"]:
            continue
        if _is_flush_right(right, page_width, cfg):
            continue
        qualifying.append((top, bottom, left, right))
    return qualifying


def detect_columns(
    words: Sequence[Word],
    excluded_ids: frozenset[int],
    page_width: float,
    page_height: float,
) -> ColumnSplit | None:
    """The gutter with the largest qualifying band score, or None for a single-column page.

    Table words are left out of the scan (AD-12); they still take part in reading order.
    """
    cfg = rules.load_rules()["layout"]["columns"]
    min_height = cfg["min_height_share"] * page_height
    boxes = segments([w for w in words if w.id not in excluded_ids])
    best: ColumnSplit | None = None
    best_score = 0.0
    for k in range(cfg["scan_start_pct"], cfg["scan_end_pct"] + 1, cfg["scan_step_pct"]):
        gutter = page_width * k / 100
        bands = _qualifying_bands(boxes, gutter, page_width, page_height)
        if not bands:
            continue
        left_cover = sum(
            max(b.bottom for b in left) - min(b.top for b in left) for _, _, left, _ in bands
        )
        right_cover = sum(
            max(b.bottom for b in right) - min(b.top for b in right) for _, _, _, right in bands
        )
        if left_cover < min_height or right_cover < min_height:
            continue
        score = sum(bottom - top for top, bottom, _, _ in bands)
        if score > best_score:
            best_score = score
            best = ColumnSplit(
                gutter=gutter,
                bands=tuple((top, bottom) for top, bottom, _, _ in bands),
            )
    return best


def reading_rows(words: Sequence[Word], split: ColumnSplit | None) -> list[list[Word]]:
    """Rows in reading order. Without columns, plain top-to-bottom rows. With columns: words above
    the first band, then per band its left rows then its right rows, then the words in the gap
    after that band."""
    if split is None:
        return group_rows(words)
    bands = split.bands
    pre: list[Word] = []
    left: list[list[Word]] = [[] for _ in bands]
    right: list[list[Word]] = [[] for _ in bands]
    gap: list[list[Word]] = [[] for _ in bands]
    for word in words:
        cy = centre_y(word)
        index = next((i for i, (top, bottom) in enumerate(bands) if top <= cy <= bottom), None)
        if index is not None:
            (left if centre_x(word) < split.gutter else right)[index].append(word)
        elif cy < bands[0][0]:
            pre.append(word)
        else:
            gap[max(i for i, (_, bottom) in enumerate(bands) if bottom < cy)].append(word)
    rows = group_rows(pre)
    for index in range(len(bands)):
        rows += group_rows(left[index])
        rows += group_rows(right[index])
        rows += group_rows(gap[index])
    return rows


def mixed_share(words: Sequence[Word], split: ColumnSplit) -> tuple[float, list[list[Word]]]:
    """Share of rows in the bands that mix left and right words when read as a simple reader
    would (rows over all page words), plus those mixed rows in order."""
    rows = group_rows(words)
    in_bands = []
    for row in rows:
        row_centre = (min(w.bbox.top for w in row) + max(w.bbox.bottom for w in row)) / 2
        if any(top <= row_centre <= bottom for top, bottom in split.bands):
            in_bands.append(row)
    if not in_bands:
        return 0.0, []
    mixed = [
        row
        for row in in_bands
        if any(centre_x(w) < split.gutter for w in row)
        and any(centre_x(w) >= split.gutter for w in row)
    ]
    return len(mixed) / len(in_bands), mixed
