"""Line grouping, columns, regions, warnings and reading order (AD-14).

Works on a Document alone: it never opens a file and never knows the parser.
"""

from __future__ import annotations

from resume_lens import rules
from resume_lens.layout.columns import ColumnSplit, detect_columns, mixed_share, reading_rows
from resume_lens.layout.lines import docx_parts, make_line
from resume_lens.model import (
    BBox,
    Document,
    LayoutResult,
    LayoutWarning,
    Line,
    Paragraph,
    Region,
    Word,
)

# (page, text, marker, bbox); bbox is None for DOCX lines.
_RawLine = tuple[int, str, str | None, BBox | None]

_RANK = {"two_columns": 0, "merged_columns": 1, "table": 2, "text_box": 3}


def _cut(text: str) -> str:
    cut: int = rules.load_rules()["layout"]["excerpt_chars"]
    return text[:cut]


def _pdf_page(
    words: list[Word],
    excluded_ids: frozenset[int],
    page: int,
    size: tuple[float, float],
    warnings: list[LayoutWarning],
) -> list[_RawLine]:
    layout_cfg = rules.load_rules()["layout"]
    split: ColumnSplit | None = detect_columns(words, excluded_ids, size[0], size[1])
    if split is not None:
        warnings.append(LayoutWarning("two_columns", page, None))
        share, mixed = mixed_share(words, split)
        if share >= layout_cfg["columns"]["merged_min_mixed_share"]:
            excerpt = "\n".join(
                " ".join(w.text for w in sorted(row, key=lambda w: (w.bbox.x0, w.id)))
                for row in mixed[: layout_cfg["excerpt_lines"]]
            )
            warnings.append(LayoutWarning("merged_columns", page, _cut(excerpt)))
    lines: list[_RawLine] = []
    for row in reading_rows(words, split):
        text, marker, bbox = make_line(row)
        if text:
            lines.append((page, text, marker, bbox))
    return lines


def _layout_pdf(document: Document, warnings: list[LayoutWarning]) -> list[_RawLine]:
    excluded = frozenset(
        word_id for region in document.regions if region.kind == "table" for word_id in region.ids
    )
    lines: list[_RawLine] = []
    for number, size in enumerate(document.page_sizes, start=1):
        page_words = [word for word in document.words if word.page == number]
        if page_words:
            lines.extend(_pdf_page(page_words, excluded, number, size, warnings))
    return lines


def _layout_docx(document: Document) -> list[_RawLine]:
    lines: list[_RawLine] = []
    for paragraph in document.paragraphs:
        for text, marker in docx_parts(paragraph):
            lines.append((paragraph.page, text, marker, None))
    return lines


def _region_warnings(document: Document) -> list[LayoutWarning]:
    words = {word.id: word for word in document.words}
    paragraphs = {paragraph.id: paragraph for paragraph in document.paragraphs}
    warnings: list[LayoutWarning] = []
    for region in document.regions:
        if region.kind in ("columns", "layout_table"):
            warnings.append(LayoutWarning("two_columns", region.page, None))
        elif region.kind in ("table", "text_box"):
            excerpt = _region_excerpt(region, document.source_format, words, paragraphs)
            warnings.append(LayoutWarning(region.kind, region.page, _cut(excerpt)))
    return warnings


def _region_excerpt(
    region: Region,
    source_format: str,
    words: dict[int, Word],
    paragraphs: dict[int, Paragraph],
) -> str:
    if source_format == "pdf":
        return " ".join(words[word_id].text for word_id in sorted(region.ids))
    return " | ".join(paragraphs[index].text for index in sorted(region.ids))


def layout(document: Document) -> LayoutResult:
    warnings: list[LayoutWarning] = []
    raw: list[_RawLine]
    if document.source_format == "pdf":
        raw = _layout_pdf(document, warnings)
    elif document.source_format == "docx":
        raw = _layout_docx(document)
    else:
        raise ValueError(f"unknown source_format: {document.source_format!r}")
    warnings.extend(_region_warnings(document))
    ordered = sorted(warnings, key=lambda w: (w.page or 0, _RANK[w.code]))
    lines = tuple(
        Line(index=index, text=text, page=page, marker=marker, bbox=bbox)
        for index, (page, text, marker, bbox) in enumerate(raw)
    )
    return LayoutResult(lines=lines, warnings=tuple(ordered), regions=document.regions)
