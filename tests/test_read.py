"""read.read in memory: statuses, caps, precedence, paths and DOCX structure.

PDFs are built with reportlab and DOCX files with python-docx, both in helpers below.
"""

from __future__ import annotations

import copy
import io
import pathlib
from collections.abc import Sequence
from typing import Any

import pytest
from docx import Document as new_docx
from docx.enum.text import WD_BREAK
from docx.oxml import parse_xml
from docx.oxml.ns import qn
from reportlab.pdfgen import canvas  # type: ignore[import-untyped]

from resume_lens import rules
from resume_lens.model import (
    STATUS_NO_TEXT_LAYER,
    STATUS_NOT_ENGLISH,
    STATUS_OK,
    STATUS_TOO_LARGE,
    STATUS_UNREADABLE,
    BBox,
    Document,
    Region,
    Word,
)
from resume_lens.read import read
from resume_lens.read.pdf import _text_box_regions


class _Page:
    """Just the page attributes `_text_box_regions` reads."""

    width = 612.0
    height = 792.0

    def __init__(self, rects: list[dict[str, Any]]) -> None:
        self.rects = rects


def _word(index: int, x0: float, top: float, x1: float, bottom: float) -> Word:
    return Word(index, f"w{index}", 1, BBox(x0, top, x1, bottom), None, None, False)


def _rect(x0: float, top: float, x1: float, bottom: float) -> dict[str, Any]:
    return {"x0": x0, "top": top, "x1": x1, "bottom": bottom}


ENGLISH_SUMMARY = (
    "I have worked as a nurse on a busy ward for six years, caring for patients and training "
    "new staff."
)
FRENCH = (
    "Je travaille comme infirmière dans un grand hôpital depuis six ans. Mon équipe s'occupe "
    "des patients et je forme les nouveaux collègues. Nous préparons les traitements avec les "
    "médecins chaque matin, puis nous suivons leur évolution pendant la journée."
)

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"
_V_NS = "urn:schemas-microsoft-com:vml"
_NSDECL = f'xmlns:w="{_W_NS}" xmlns:mc="{_MC_NS}" xmlns:v="{_V_NS}"'


def _pdf(pages: Sequence[Sequence[str | tuple[str, str]]]) -> bytes:
    """One PDF with the given pages. A line is text, or (text, font name)."""
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=(612, 792), invariant=1)
    for lines in pages:
        y = 720
        for line in lines:
            text, font = (line, "Helvetica") if isinstance(line, str) else line
            pdf.setFont(font, 11)
            pdf.drawString(72, y, text)
            y -= 18
        pdf.showPage()
    pdf.save()
    return buf.getvalue()


def _blank_pdf(pages: int) -> bytes:
    return _pdf([[] for _ in range(pages)])


def _docx(build: Any) -> bytes:
    document = new_docx()
    build(document)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def _simple_docx(lines: Sequence[str]) -> bytes:
    def build(document: Any) -> None:
        for line in lines:
            document.add_paragraph(line)

    return _docx(build)


def _text_box_xml(text: str) -> str:
    return (
        f"<w:r {_NSDECL}><w:pict><v:shape><v:textbox><w:txbxContent>"
        f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"
        "</w:txbxContent></v:textbox></v:shape></w:pict></w:r>"
    )


def _append_xml(paragraph: Any, xml: str) -> None:
    paragraph._p.append(parse_xml(xml))


def _with_caps(monkeypatch: pytest.MonkeyPatch, **read_caps: int) -> None:
    data = copy.deepcopy(rules.load_rules())
    data["read"].update(read_caps)
    monkeypatch.setattr(rules, "load_rules", lambda: data)


def _with_docx_caps(monkeypatch: pytest.MonkeyPatch, **docx_caps: int) -> None:
    data = copy.deepcopy(rules.load_rules())
    data["read"]["docx"].update(docx_caps)
    monkeypatch.setattr(rules, "load_rules", lambda: data)


# --- ok documents -----------------------------------------------------------------------------


def test_ok_pdf_gives_words_and_page_sizes() -> None:
    pdf = _pdf(
        [
            [("Jordan Example", "Helvetica-Bold"), ENGLISH_SUMMARY],
            [ENGLISH_SUMMARY],
        ]
    )
    result = read(pdf)
    assert result.status == STATUS_OK
    document = result.document
    assert isinstance(document, Document)
    assert document.source_format == "pdf"
    assert document.page_count == 2
    assert len(document.page_sizes) == 2
    assert [word.id for word in document.words] == list(range(len(document.words)))
    assert {word.page for word in document.words} == {1, 2}
    bold_words = [word for word in document.words if word.text == "Jordan"]
    assert bold_words and bold_words[0].bold is True
    assert document.paragraphs == ()


def test_ok_docx_gives_paragraphs() -> None:
    result = read(_simple_docx(["Jordan Example", ENGLISH_SUMMARY]))
    assert result.status == STATUS_OK
    document = result.document
    assert isinstance(document, Document)
    assert document.source_format == "docx"
    assert [p.text for p in document.paragraphs] == ["Jordan Example", ENGLISH_SUMMARY]
    assert [p.id for p in document.paragraphs] == [0, 1]
    assert document.words == ()


# --- statuses -----------------------------------------------------------------------------------


def test_random_bytes_are_unreadable() -> None:
    assert read(b"\x00\x01\x02 not a document at all").status == STATUS_UNREADABLE


def test_empty_bytes_are_unreadable() -> None:
    assert read(b"").status == STATUS_UNREADABLE


def test_pdf_magic_with_garbage_body_is_unreadable() -> None:
    result = read(b"%PDF-1.4 this is not really a pdf body")
    assert result.status == STATUS_UNREADABLE
    assert result.document is None


def test_zip_magic_that_is_not_a_word_file_is_unreadable() -> None:
    result = read(b"PK\x03\x04 not a zip file really")
    assert result.status == STATUS_UNREADABLE


def test_blank_pdf_is_no_text_layer() -> None:
    result = read(_blank_pdf(1))
    assert result.status == STATUS_NO_TEXT_LAYER
    assert result.document is None


def test_docx_with_only_empty_paragraph_is_no_text_layer() -> None:
    result = read(_simple_docx([""]))
    assert result.status == STATUS_NO_TEXT_LAYER
    assert result.document is None


def test_french_pdf_is_not_english() -> None:
    result = read(_pdf([[FRENCH]]))
    assert result.status == STATUS_NOT_ENGLISH
    assert result.document is None


def test_french_docx_is_not_english() -> None:
    result = read(_simple_docx([FRENCH]))
    assert result.status == STATUS_NOT_ENGLISH
    assert result.document is None


def test_eleven_page_pdf_is_too_large() -> None:
    pages = [[ENGLISH_SUMMARY] for _ in range(11)]
    result = read(_pdf(pages))
    assert result.status == STATUS_TOO_LARGE
    assert result.document is None


def test_docx_with_ten_explicit_page_breaks_is_too_large() -> None:
    def build(document: Any) -> None:
        for _ in range(10):
            paragraph = document.add_paragraph(ENGLISH_SUMMARY)
            paragraph.add_run().add_break(WD_BREAK.PAGE)
        document.add_paragraph(ENGLISH_SUMMARY)

    result = read(_docx(build))
    assert result.status == STATUS_TOO_LARGE


def test_docx_with_nine_explicit_page_breaks_is_ok() -> None:
    def build(document: Any) -> None:
        for _ in range(9):
            paragraph = document.add_paragraph(ENGLISH_SUMMARY)
            paragraph.add_run().add_break(WD_BREAK.PAGE)
        document.add_paragraph(ENGLISH_SUMMARY)

    result = read(_docx(build))
    assert result.status == STATUS_OK
    assert result.document is not None
    assert result.document.page_count == 10


# --- caps and precedence --------------------------------------------------------------------------


def test_pdf_magic_over_max_bytes_is_too_large_before_parsing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    max_bytes = rules.load_rules()["read"]["max_bytes"]
    data = b"%PDF-" + b"0" * (max_bytes + 1)
    assert read(data).status == STATUS_TOO_LARGE


def test_garbage_without_magic_over_max_bytes_is_unreadable() -> None:
    max_bytes = rules.load_rules()["read"]["max_bytes"]
    assert read(b"0" * (max_bytes + 1)).status == STATUS_UNREADABLE


def test_small_max_bytes_gives_too_large(monkeypatch: pytest.MonkeyPatch) -> None:
    pdf = _pdf([[ENGLISH_SUMMARY]])
    _with_caps(monkeypatch, max_bytes=len(pdf) - 1)
    assert read(pdf).status == STATUS_TOO_LARGE


def test_small_max_pages_gives_too_large(monkeypatch: pytest.MonkeyPatch) -> None:
    pdf = _pdf([[ENGLISH_SUMMARY], [ENGLISH_SUMMARY]])
    _with_caps(monkeypatch, max_pages=1)
    assert read(pdf).status == STATUS_TOO_LARGE


def test_small_docx_uncompressed_cap_gives_too_large(monkeypatch: pytest.MonkeyPatch) -> None:
    _with_docx_caps(monkeypatch, max_uncompressed_bytes=1000)
    assert read(_simple_docx([ENGLISH_SUMMARY] * 20)).status == STATUS_TOO_LARGE


def test_min_text_chars_gives_no_text_layer(monkeypatch: pytest.MonkeyPatch) -> None:
    _with_caps(monkeypatch, min_text_chars=10_000)
    assert read(_simple_docx([ENGLISH_SUMMARY])).status == STATUS_NO_TEXT_LAYER


# --- paths ----------------------------------------------------------------------------------


def test_str_and_pathlike_paths_are_read_as_paths(tmp_path: pathlib.Path) -> None:
    target = tmp_path / "resume.pdf"
    target.write_bytes(_pdf([[ENGLISH_SUMMARY]]))
    assert read(str(target)).status == STATUS_OK
    assert read(target).status == STATUS_OK


def test_str_that_is_content_is_a_path_not_content() -> None:
    assert read("%PDF-1.4 content as a str").status == STATUS_UNREADABLE


def test_missing_path_is_unreadable(tmp_path: pathlib.Path) -> None:
    assert read(tmp_path / "missing.pdf").status == STATUS_UNREADABLE
    assert read(str(tmp_path / "missing.docx")).status == STATUS_UNREADABLE


def test_directory_is_unreadable(tmp_path: pathlib.Path) -> None:
    assert read(tmp_path).status == STATUS_UNREADABLE


# --- DOCX structure -----------------------------------------------------------------------------


def test_text_box_paragraph_appears_once_after_its_host() -> None:
    def build(document: Any) -> None:
        host = document.add_paragraph("Host paragraph with enough text here")
        _append_xml(host, _text_box_xml("Boxed sentence about nursing care"))
        document.add_paragraph("After the host paragraph text")

    document = read(_docx(build)).document
    assert document is not None
    texts = [p.text for p in document.paragraphs]
    assert texts == [
        "Host paragraph with enough text here",
        "Boxed sentence about nursing care",
        "After the host paragraph text",
    ]
    box = [r for r in document.regions if r.kind == "text_box"]
    assert box == [Region("text_box", 1, (1,))]


def test_table_gives_table_region_row_major() -> None:
    def build(document: Any) -> None:
        table = document.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "Cell A1 with words"
        table.cell(0, 1).text = "Cell A2 with words"
        table.cell(1, 0).text = "Cell B1 with words"
        table.cell(1, 1).text = "Cell B2 with words"

    document = read(_docx(build)).document
    assert document is not None
    assert [p.text for p in document.paragraphs] == [
        "Cell A1 with words",
        "Cell A2 with words",
        "Cell B1 with words",
        "Cell B2 with words",
    ]
    assert document.regions == (Region("table", 1, (0, 1, 2, 3)),)


def test_layout_table_gives_layout_table_region_only() -> None:
    def build(document: Any) -> None:
        table = document.add_table(rows=1, cols=2)
        for cell in table.rows[0].cells:
            cell.text = "First line of the cell"
            for line in ("Second line of the cell", "Third line of the cell"):
                cell.add_paragraph(line)

    document = read(_docx(build)).document
    assert document is not None
    kinds = [region.kind for region in document.regions]
    assert kinds == ["layout_table"]
    assert len(document.paragraphs) == 6


def test_two_column_section_gives_columns_region() -> None:
    def build(document: Any) -> None:
        for line in ("Skills in the left column", "Education in the right column"):
            document.add_paragraph(line)
        sect = document.element.body.find(qn("w:sectPr"))
        cols = sect.find(qn("w:cols"))  # python-docx already writes one without w:num
        cols.set(qn("w:num"), "2")

    document = read(_docx(build)).document
    assert document is not None
    assert [r.kind for r in document.regions] == ["columns"]
    assert document.regions[0].ids == (0, 1)


def test_page_break_puts_later_paragraphs_on_page_two() -> None:
    def build(document: Any) -> None:
        document.add_paragraph("First page paragraph text")
        document.add_page_break()
        document.add_paragraph("Second page paragraph text")

    document = read(_docx(build)).document
    assert document is not None
    assert [p.page for p in document.paragraphs] == [1, 2]
    assert document.page_count == 2


def test_alternate_content_text_box_is_read_once() -> None:
    def build(document: Any) -> None:
        host = document.add_paragraph("Host paragraph with enough text here")
        alternate = (
            f"<mc:AlternateContent {_NSDECL}>"
            '<mc:Choice Requires="wps"><w:r><w:pict><v:shape><v:textbox><w:txbxContent>'
            "<w:p><w:r><w:t>Shared box text here</w:t></w:r></w:p>"
            "</w:txbxContent></v:textbox></v:shape></w:pict></w:r></mc:Choice>"
            "<mc:Fallback><w:r><w:pict><v:shape><v:textbox><w:txbxContent>"
            "<w:p><w:r><w:t>Shared box text here</w:t></w:r></w:p>"
            "</w:txbxContent></v:textbox></v:shape></w:pict></w:r></mc:Fallback>"
            "</mc:AlternateContent>"
        )
        _append_xml(host, alternate)

    document = read(_docx(build)).document
    assert document is not None
    texts = [p.text for p in document.paragraphs]
    assert texts.count("Shared box text here") == 1
    assert texts.count("Host paragraph with enough text here") == 1


# --- text normalisation ---------------------------------------------------------------------


def test_nbsp_becomes_space_and_text_is_nfc() -> None:
    decomposed = "Résumé of nursing care"  # e + combining acute, NFD
    composed = "Résumé of nursing care"  # precomposed, NFC
    result = read(_simple_docx([f"Nursing care for patients {decomposed}", composed]))
    assert result.status == STATUS_OK
    document = result.document
    assert document is not None
    first, second = document.paragraphs[0].text, document.paragraphs[1].text
    assert " " not in first
    assert first == f"Nursing care for patients {composed}"
    assert second == composed


# --- content controls and wrappers (DOCX) ------------------------------------------------------


def _sdt(text: str) -> str:
    return (
        f'<w:sdt {_NSDECL}><w:sdtPr><w:alias w:val="Field"/></w:sdtPr><w:sdtContent>'
        f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"
        "</w:sdtContent></w:sdt>"
    )


def test_block_sdt_text_is_read_in_body_order() -> None:
    def build(document: Any) -> None:
        document.add_paragraph("Before the content control text")
        body = document.element.body
        body.insert(len(body) - 1, parse_xml(_sdt("Inside a block content control")))
        document.add_paragraph("After the content control text")

    document = read(_docx(build)).document
    assert document is not None
    assert [p.text for p in document.paragraphs] == [
        "Before the content control text",
        "Inside a block content control",
        "After the content control text",
    ]


def test_sdt_only_document_is_ok_not_no_text_layer() -> None:
    def build(document: Any) -> None:
        body = document.element.body
        body.insert(0, parse_xml(_sdt("The only text is in a content control")))

    result = read(_docx(build))
    assert result.status == STATUS_OK
    assert result.document is not None
    assert [p.text for p in result.document.paragraphs] == ["The only text is in a content control"]


def test_sdt_inside_a_table_cell_is_read() -> None:
    def build(document: Any) -> None:
        table = document.add_table(rows=1, cols=2)
        table.cell(0, 0).text = "Plain cell text here"
        table.cell(0, 1)._tc.append(parse_xml(_sdt("Cell content control text")))

    document = read(_docx(build)).document
    assert document is not None
    assert [p.text for p in document.paragraphs] == [
        "Plain cell text here",
        "Cell content control text",
    ]
    assert document.regions == (Region("table", 1, (0, 1)),)


def test_sdt_wrapped_cell_paragraphs_still_count_as_a_layout_table() -> None:
    def build(document: Any) -> None:
        table = document.add_table(rows=1, cols=2)
        for cell in table.rows[0].cells:
            cell.text = "First line of the cell"
            cell._tc.append(
                parse_xml(
                    f"<w:sdt {_NSDECL}><w:sdtContent>"
                    "<w:p><w:r><w:t>Second line of the cell</w:t></w:r></w:p>"
                    "<w:p><w:r><w:t>Third line of the cell</w:t></w:r></w:p>"
                    "</w:sdtContent></w:sdt>"
                )
            )

    document = read(_docx(build)).document
    assert document is not None
    assert [region.kind for region in document.regions] == ["layout_table"]


def test_inline_sdt_inside_a_paragraph_is_read_once() -> None:
    def build(document: Any) -> None:
        host = document.add_paragraph("Visible text before the field ")
        host._p.append(
            parse_xml(
                f"<w:sdt {_NSDECL}><w:sdtPr/><w:sdtContent>"
                "<w:r><w:t>inline field value</w:t></w:r>"
                "</w:sdtContent></w:sdt>"
            )
        )

    document = read(_docx(build)).document
    assert document is not None
    assert [p.text for p in document.paragraphs] == [
        "Visible text before the field inline field value"
    ]


# --- PDF full-width shaded bar --------------------------------------------------------------------


def test_full_width_shaded_band_around_a_heading_is_not_a_text_box() -> None:
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=(612, 792), invariant=1)
    pdf.setFillGray(0.85)
    pdf.rect(72, 500, 468, 24, stroke=0, fill=1)  # full text width, shaded
    pdf.setFillGray(0.0)
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(80, 507, "Skills")
    pdf.setFont("Helvetica", 11)
    for index, line in enumerate(["Body text starts the page here", ENGLISH_SUMMARY]):
        pdf.drawString(72, 460 - index * 18, line)
    pdf.showPage()
    pdf.save()

    document = read(buf.getvalue()).document
    assert document is not None
    assert [r for r in document.regions if r.kind == "text_box"] == []


# --- DOCX page header (story 4): the first section's header is read before the body ---------

_BODY_LONG = "Registered nurse with six years of experience on medical and surgical wards."


def test_header_paragraph_comes_first_with_id_zero_on_page_one() -> None:
    def build(document: Any) -> None:
        section = document.sections[0]
        section.header.is_linked_to_previous = False
        section.header.paragraphs[0].text = "jane@x.org | 555-0134"
        document.add_paragraph("Jane Doe")
        document.add_paragraph(_BODY_LONG)

    document = read(_docx(build)).document
    assert document is not None
    assert [p.text for p in document.paragraphs] == [
        "jane@x.org | 555-0134",
        "Jane Doe",
        _BODY_LONG,
    ]
    assert [p.id for p in document.paragraphs] == [0, 1, 2]
    assert document.paragraphs[0].page == 1


def test_no_header_definition_gives_the_same_paragraphs_as_before() -> None:
    lines = ["Jane Doe", _BODY_LONG]
    document = read(_simple_docx(lines)).document
    assert document is not None
    assert [p.text for p in document.paragraphs] == lines


def test_first_page_header_is_read_and_the_default_header_is_not() -> None:
    def build(document: Any) -> None:
        section = document.sections[0]
        section.different_first_page_header_footer = True
        section.first_page_header.is_linked_to_previous = False
        section.first_page_header.paragraphs[0].text = "First page contact"
        section.header.is_linked_to_previous = False
        section.header.paragraphs[0].text = "Default header text"
        document.add_paragraph(_BODY_LONG)

    document = read(_docx(build)).document
    assert document is not None
    texts = [p.text for p in document.paragraphs]
    assert texts == ["First page contact", _BODY_LONG]


def test_footer_is_not_read() -> None:
    def build(document: Any) -> None:
        section = document.sections[0]
        section.footer.is_linked_to_previous = False
        section.footer.paragraphs[0].text = "Footer text 2019"
        document.add_paragraph(_BODY_LONG)

    document = read(_docx(build)).document
    assert document is not None
    assert [p.text for p in document.paragraphs] == [_BODY_LONG]


def test_header_text_appears_once() -> None:
    def build(document: Any) -> None:
        section = document.sections[0]
        section.header.is_linked_to_previous = False
        section.header.paragraphs[0].text = "jane@x.org"
        document.add_paragraph(_BODY_LONG)

    document = read(_docx(build)).document
    assert document is not None
    assert [p.text for p in document.paragraphs].count("jane@x.org") == 1


def test_header_is_not_part_of_the_columns_region() -> None:
    def build(document: Any) -> None:
        section = document.sections[0]
        section.header.is_linked_to_previous = False
        section.header.paragraphs[0].text = "jane@x.org | 555-0134"
        document.add_paragraph("Skills in the left column")
        document.add_paragraph("Education in the right column")
        sect = document.element.body.find(qn("w:sectPr"))
        sect.find(qn("w:cols")).set(qn("w:num"), "2")

    document = read(_docx(build)).document
    assert document is not None
    assert [r.kind for r in document.regions] == ["columns"]
    assert document.regions[0].ids == (1, 2)


def test_contact_in_the_header_reaches_the_fields() -> None:
    from resume_lens.fields import extract_fields
    from resume_lens.layout import layout
    from resume_lens.sections import split_sections

    def build(document: Any) -> None:
        section = document.sections[0]
        section.header.is_linked_to_previous = False
        section.header.paragraphs[0].text = "jane@x.org | 555-0134"
        document.add_paragraph("Jane Doe")
        document.add_paragraph("Summary")
        document.add_paragraph(_BODY_LONG)

    document = read(_docx(build)).document
    assert document is not None
    lay = layout(document)
    result = extract_fields(lay.lines, split_sections(lay.lines))
    assert result.contact is not None
    assert result.contact.name == "Jane Doe"
    assert result.contact.email == "jane@x.org"


def test_a_small_rectangle_around_two_words_is_not_a_text_box() -> None:
    page = _Page([_rect(100.0, 100.0, 160.0, 118.0)])
    words = [_word(0, 105.0, 105.0, 130.0, 115.0), _word(1, 135.0, 105.0, 155.0, 115.0)]
    assert _text_box_regions(page, 1, words, []) == []


def test_a_rectangle_around_four_words_is_a_text_box() -> None:
    page = _Page([_rect(100.0, 100.0, 200.0, 118.0)])
    words = [_word(i, 105.0 + 24 * i, 105.0, 125.0 + 24 * i, 115.0) for i in range(4)]
    assert _text_box_regions(page, 1, words, []) == [Region("text_box", 1, (0, 1, 2, 3))]
