"""PDF reader (pdfplumber). Words, per-page sizes, and table and text_box regions over word ids."""

from __future__ import annotations

import io
import unicodedata
from collections.abc import Sequence
from typing import Any

import pdfplumber

from resume_lens import rules
from resume_lens.model import (
    STATUS_NO_TEXT_LAYER,
    STATUS_OK,
    STATUS_TOO_LARGE,
    BBox,
    Document,
    ReadResult,
    Region,
    Word,
)


def _normalise(text: str) -> str:
    return unicodedata.normalize("NFC", text).replace(" ", " ")


def _centre(word: Word) -> float:
    return (word.bbox.top + word.bbox.bottom) / 2


def _height(word: Word) -> float:
    return word.bbox.bottom - word.bbox.top


def _group_rows(words: Sequence[Word]) -> list[list[Word]]:
    """Rows by vertical centre. Same rule as layout/lines.py, kept local (no stage imports)."""
    tolerance = rules.load_rules()["layout"]["line_center_tolerance"]
    ordered = sorted(words, key=lambda w: (_centre(w), w.bbox.x0, w.id))
    rows: list[list[Word]] = []
    anchor: Word | None = None
    for word in ordered:
        if anchor is None or abs(_centre(word) - _centre(anchor)) > tolerance * max(
            _height(word), _height(anchor)
        ):
            rows.append([word])
            anchor = word
        else:
            rows[-1].append(word)
    return [sorted(row, key=lambda w: (w.bbox.x0, w.id)) for row in rows]


def _contains_point(bbox: BBox, x: float, y: float) -> bool:
    return bbox.x0 <= x <= bbox.x1 and bbox.top <= y <= bbox.bottom


def _extract_words(page: Any, page_number: int, first_id: int) -> list[Word]:
    cfg = rules.load_rules()["read"]
    raw = page.extract_words(
        x_tolerance=cfg["pdf_x_tolerance"],
        y_tolerance=cfg["pdf_y_tolerance"],
        keep_blank_chars=False,
        use_text_flow=False,
        extra_attrs=["fontname", "size"],
    )
    markers = [m.casefold() for m in cfg["bold_font_markers"]]
    words: list[Word] = []
    for item in raw:
        text = _normalise(str(item["text"]))
        if not text.strip():
            continue
        font_name = str(item["fontname"])
        words.append(
            Word(
                id=first_id + len(words),
                text=text,
                page=page_number,
                bbox=BBox(
                    float(item["x0"]),
                    float(item["top"]),
                    float(item["x1"]),
                    float(item["bottom"]),
                ),
                font_name=font_name,
                size=float(item["size"]),
                bold=any(marker in font_name.casefold() for marker in markers),
            )
        )
    return words


def _table_regions(
    page: Any, page_number: int, words: Sequence[Word]
) -> tuple[list[Region], list[BBox]]:
    regions: list[Region] = []
    boxes: list[BBox] = []
    for table in page.find_tables():
        x0, top, x1, bottom = table.bbox
        box = BBox(float(x0), float(top), float(x1), float(bottom))
        boxes.append(box)
        ids = tuple(
            w.id for w in words if _contains_point(box, (w.bbox.x0 + w.bbox.x1) / 2, _centre(w))
        )
        if ids:
            regions.append(Region("table", page_number, ids))
    return regions, boxes


def _rect_key(rect: dict[str, Any]) -> tuple[float, float, float, float]:
    return (
        round(float(rect["x0"]), 1),
        round(float(rect["top"]), 1),
        round(float(rect["x1"]), 1),
        round(float(rect["bottom"]), 1),
    )


def _text_box_regions(
    page: Any,
    page_number: int,
    words: Sequence[Word],
    table_boxes: Sequence[BBox],
) -> list[Region]:
    cfg = rules.load_rules()["read"]["text_box"]
    if not words:
        return []
    page_width, page_height = float(page.width), float(page.height)
    page_area = page_width * page_height
    text_width = page_width - 2 * min(w.bbox.x0 for w in words)
    regions: list[Region] = []
    seen: set[tuple[float, float, float, float]] = set()
    for rect in page.rects:
        key = _rect_key(rect)
        if key in seen:
            continue
        seen.add(key)
        x0, top, x1, bottom = (
            float(rect["x0"]),
            float(rect["top"]),
            float(rect["x1"]),
            float(rect["bottom"]),
        )
        width, height = x1 - x0, bottom - top
        if width < cfg["min_width"] or height < cfg["min_height"]:
            continue
        if width * height > cfg["max_area_share"] * page_area:
            continue
        if width >= cfg["max_line_width_share"] * text_width:
            continue  # a full-width band (shaded heading bar, page frame) is not a box
        centre_x, centre_y = (x0 + x1) / 2, (top + bottom) / 2
        if any(_contains_point(box, centre_x, centre_y) for box in table_boxes):
            continue
        tol = cfg["tolerance"]
        enclosed = [
            w
            for w in words
            if w.bbox.x0 >= x0 - tol
            and w.bbox.x1 <= x1 + tol
            and w.bbox.top >= top - tol
            and w.bbox.bottom <= bottom + tol
        ]
        if len(enclosed) < cfg["min_words"]:
            continue  # a badge or pill around one to three words is not a text box
        rows = _group_rows(enclosed)
        narrow_line = any(
            max(w.bbox.x1 for w in row) - min(w.bbox.x0 for w in row)
            <= cfg["max_line_width_share"] * text_width
            for row in rows
        )
        if narrow_line:
            regions.append(Region("text_box", page_number, tuple(sorted(w.id for w in enclosed))))
    return regions


def read_pdf(data: bytes) -> ReadResult:
    cfg = rules.load_rules()["read"]
    words: list[Word] = []
    regions: list[Region] = []
    page_sizes: list[tuple[float, float]] = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        page_count = len(pdf.pages)
        if page_count > cfg["max_pages"]:
            return ReadResult(STATUS_TOO_LARGE, None)
        for number, page in enumerate(pdf.pages, start=1):
            page_sizes.append((float(page.width), float(page.height)))
            page_words = _extract_words(page, number, len(words))
            words.extend(page_words)
            table_regions, table_boxes = _table_regions(page, number, page_words)
            regions.extend(table_regions)
            regions.extend(_text_box_regions(page, number, page_words, table_boxes))
    text_chars = sum(len("".join(w.text.split())) for w in words)
    if text_chars < cfg["min_text_chars"]:
        return ReadResult(STATUS_NO_TEXT_LAYER, None)
    document = Document(
        source_format="pdf",
        page_count=page_count,
        words=tuple(words),
        regions=tuple(regions),
        page_sizes=tuple(page_sizes),
    )
    return ReadResult(STATUS_OK, document)
