"""DOCX reader (python-docx plus oxml). Paragraphs in document order, with regions over ids."""

from __future__ import annotations

import io
import unicodedata
import zipfile
from collections.abc import Iterator
from typing import Any

import docx
from docx.oxml.ns import qn

from resume_lens import rules
from resume_lens.model import (
    STATUS_NO_TEXT_LAYER,
    STATUS_OK,
    STATUS_TOO_LARGE,
    Document,
    Paragraph,
    ReadResult,
    Region,
)

_MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
_TXBX = qn("w:txbxContent")
_PPR = qn("w:pPr")
_P = qn("w:p")
_TBL = qn("w:tbl")
_SDT = qn("w:sdt")
_SDT_CONTENT = qn("w:sdtContent")
_CUSTOM_XML = qn("w:customXml")
_INS = qn("w:ins")
_MOVE_TO = qn("w:moveTo")
_DEL = qn("w:del")
# Block-level wrappers whose children are block content (paragraphs, tables, rows, cells).
_UNWRAP = frozenset({_CUSTOM_XML, _INS, _MOVE_TO})
_TR = qn("w:tr")
_TC = qn("w:tc")
_R = qn("w:r")
_RPR = qn("w:rPr")
_T = qn("w:t")
_TAB = qn("w:tab")
_BR = qn("w:br")
_CR = qn("w:cr")
_TYPE = qn("w:type")
_VAL = qn("w:val")
_B = qn("w:b")
_SECT_PR = qn("w:sectPr")
_COLS = qn("w:cols")
_COL = qn("w:col")
_NUM = qn("w:num")
_PAGE_BREAK_BEFORE = qn("w:pageBreakBefore")
_PSTYLE = qn("w:pStyle")
_OFF_VALUES = ("0", "false", "off")


def _normalise(text: str) -> str:
    return unicodedata.normalize("NFC", text).replace(" ", " ")


def _walk(node: Any, out: list[str], runs: list[tuple[str, bool]]) -> int:
    """Append the text of `node`'s content to `out`, one entry per run in `runs`.

    Returns the number of explicit page breaks (`w:br type="page"`) found below `node`.
    """
    breaks = 0
    for child in node:
        tag = child.tag
        if tag in (_TXBX, _MC_FALLBACK, _PPR):
            continue
        if tag == _T:
            out.append(child.text or "")
        elif tag == _TAB:
            out.append("\t")
        elif tag == _BR:
            if child.get(_TYPE) == "page":
                breaks += 1
            else:
                out.append("\n")
        elif tag == _CR:
            out.append("\n")
        elif tag == _R:
            local: list[str] = []
            breaks += _walk(child, local, runs)
            text = "".join(local)
            out.append(text)
            runs.append((text, _is_bold(child)))
        else:
            breaks += _walk(child, out, runs)
    return breaks


def _is_bold(run: Any) -> bool:
    rpr = run.find(_RPR)
    if rpr is None:
        return False
    bold = rpr.find(_B)
    if bold is None:
        return False
    return str(bold.get(_VAL, "true")).casefold() not in _OFF_VALUES


def _paragraph_text(p: Any) -> tuple[str, int, bool]:
    """(text, explicit page breaks, bold) for one w:p, without text-box or fallback content."""
    out: list[str] = []
    runs: list[tuple[str, bool]] = []
    breaks = _walk(p, out, runs)
    text_runs = [bold for text, bold in runs if text.strip()]
    bold = bool(text_runs) and all(text_runs)
    return "".join(out), breaks, bold


def _block_children(element: Any, tag: str) -> Iterator[Any]:
    """Children with `tag`, looking through block-level content controls and wrappers.

    Deleted content (w:del) is skipped.
    """
    for child in element:
        if child.tag == tag:
            yield child
        elif child.tag == _SDT:
            content = child.find(_SDT_CONTENT)
            if content is not None:
                yield from _block_children(content, tag)
        elif child.tag in _UNWRAP:
            yield from _block_children(child, tag)


def _is_page_break_before(p: Any) -> bool:
    ppr = p.find(_PPR)
    if ppr is None:
        return False
    element = ppr.find(_PAGE_BREAK_BEFORE)
    if element is None:
        return False
    return str(element.get(_VAL, "true")).casefold() not in _OFF_VALUES


def _style(p: Any) -> str | None:
    ppr = p.find(_PPR)
    if ppr is None:
        return None
    pstyle = ppr.find(_PSTYLE)
    if pstyle is None:
        return None
    value = pstyle.get(_VAL)
    return str(value) if value is not None else None


def _column_count(sect_pr: Any) -> int:
    cols = sect_pr.find(_COLS)
    if cols is None:
        return 1
    num = cols.get(_NUM)
    if num is not None:
        return int(num)
    col_children = len(cols.findall(_COL))
    return col_children if col_children else 1


def _owned_text_boxes(p: Any) -> list[Any]:
    """Text boxes hosted by `p`: no other txbxContent and no mc:Fallback between them and `p`."""
    hosted: list[Any] = []
    for txbx in p.iter(_TXBX):
        owned = True
        ancestor = txbx.getparent()
        while ancestor is not None and ancestor is not p:
            if ancestor.tag in (_TXBX, _MC_FALLBACK):
                owned = False
                break
            ancestor = ancestor.getparent()
        if owned:
            hosted.append(txbx)
    return hosted


class _Builder:
    def __init__(self) -> None:
        self.cfg: dict[str, Any] = rules.load_rules()["read"]["docx"]
        self.paragraphs: list[Paragraph] = []
        self.regions: list[Region] = []
        self.page = 1
        self.total_breaks = 0
        # Depth inside tables and text boxes; section breaks count only at depth 0.
        self.nested = 0
        # Body-level sectPr values seen since the last body child was emitted.
        self.pending_sections: list[Any] = []

    def emit_child(self, child: Any) -> None:
        if child.tag == _P:
            self.emit_paragraph(child)
        elif child.tag == _TBL:
            self.emit_table(child)
        elif child.tag == _SDT:
            content = child.find(_SDT_CONTENT)
            if content is not None:
                self.emit_container(content)
        elif child.tag in _UNWRAP:
            self.emit_container(child)
        # w:del and anything else at block level: ignored.

    def emit_container(self, element: Any) -> None:
        for child in element:
            self.emit_child(child)

    def emit_table(self, table: Any) -> None:
        start = len(self.paragraphs)
        rich = 0
        self.nested += 1
        for tr in _block_children(table, _TR):
            for tc in _block_children(tr, _TC):
                if self._is_rich_cell(tc):
                    rich += 1
                self.emit_container(tc)
        self.nested -= 1
        ids = tuple(range(start, len(self.paragraphs)))
        if not ids:
            return
        kind = "layout_table" if rich >= self.cfg["layout_table_min_rich_cells"] else "table"
        self.regions.append(Region(kind, self.paragraphs[ids[0]].page, ids))

    def _is_rich_cell(self, tc: Any) -> bool:
        texts = [_paragraph_text(p)[0].strip() for p in _block_children(tc, _P)]
        non_empty = [text for text in texts if text]
        chars = sum(len(text) for text in non_empty)
        return bool(
            len(non_empty) >= self.cfg["layout_table_min_cell_paragraphs"]
            or chars >= self.cfg["layout_table_min_cell_chars"]
        )

    def emit_paragraph(self, p: Any) -> None:
        if _is_page_break_before(p):
            self.page += 1
            self.total_breaks += 1
        raw, breaks, bold = _paragraph_text(p)
        page = self.page
        self.page += breaks
        self.total_breaks += breaks
        text = _normalise(raw)
        if text.strip():
            self.paragraphs.append(
                Paragraph(
                    id=len(self.paragraphs),
                    text=text,
                    page=page,
                    style=_style(p),
                    bold=bold,
                )
            )
        if self.nested == 0:
            ppr = p.find(_PPR)
            sect = ppr.find(_SECT_PR) if ppr is not None else None
            if sect is not None:
                self.pending_sections.append(sect)
        for txbx in _owned_text_boxes(p):
            start = len(self.paragraphs)
            self.nested += 1
            self.emit_container(txbx)
            self.nested -= 1
            if len(self.paragraphs) > start:
                self.regions.append(
                    Region("text_box", page, tuple(range(start, len(self.paragraphs))))
                )


def read_docx(data: bytes) -> ReadResult:
    cfg = rules.load_rules()["read"]
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        uncompressed = sum(info.file_size for info in archive.infolist())
    if uncompressed > cfg["docx"]["max_uncompressed_bytes"]:
        return ReadResult(STATUS_TOO_LARGE, None)

    word = docx.Document(io.BytesIO(data))
    body = word.element.body
    builder = _Builder()
    # Page header of the first section (first-page header when defined, else the default one).
    section = word.sections[0]
    candidates = [section.first_page_header] if section.different_first_page_header_footer else []
    candidates.append(section.header)
    for header in candidates:
        if not header.is_linked_to_previous:  # a real header definition exists
            builder.emit_container(header._element)  # w:hdr; no public accessor
            break
    builder.pending_sections.clear()
    section_start = len(builder.paragraphs)  # header paragraphs are not part of the column region

    def close_section(sect_pr: Any) -> None:
        nonlocal section_start
        if _column_count(sect_pr) >= 2 and len(builder.paragraphs) > section_start:
            builder.regions.append(
                Region(
                    "columns",
                    builder.paragraphs[section_start].page,
                    tuple(range(section_start, len(builder.paragraphs))),
                )
            )
        section_start = len(builder.paragraphs)

    for child in body:
        builder.emit_child(child)
        for sect in builder.pending_sections:
            close_section(sect)
        builder.pending_sections.clear()
    final_sect = body.find(_SECT_PR)
    if final_sect is not None:
        close_section(final_sect)

    pages = 1 + builder.total_breaks
    if pages > cfg["max_pages"]:
        return ReadResult(STATUS_TOO_LARGE, None)
    text_chars = sum(len("".join(p.text.split())) for p in builder.paragraphs)
    if text_chars < cfg["min_text_chars"]:
        return ReadResult(STATUS_NO_TEXT_LAYER, None)
    document = Document(
        source_format="docx",
        page_count=pages,
        paragraphs=tuple(builder.paragraphs),
        regions=tuple(builder.regions),
    )
    return ReadResult(STATUS_OK, document)
