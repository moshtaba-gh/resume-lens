"""Generate the resume and job fixtures under tests/fixtures/.

Writes only PDF, DOCX and TXT files. Expected JSON files are hand-written and committed; this
script never produces them. All content is invented (see fixture_content.py).

Output is reproducible: reportlab runs with `invariant=1`, DOCX core properties have fixed dates
and author, and every DOCX zip entry has a fixed timestamp.

Run from the repo root as `uv run python -m tools.generate_fixtures` (the package form, because
`tools/__init__.py` makes `tools` a package).
"""

from __future__ import annotations

import io
import textwrap
import zipfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from docx import Document as new_docx
from docx.document import Document as DocxDocument
from docx.enum.text import WD_BREAK
from docx.oxml import parse_xml
from docx.oxml.ns import qn
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors  # type: ignore[import-untyped]
from reportlab.lib.pagesizes import letter  # type: ignore[import-untyped]
from reportlab.lib.utils import ImageReader, simpleSplit  # type: ignore[import-untyped]
from reportlab.pdfgen import canvas  # type: ignore[import-untyped]
from reportlab.platypus import Table, TableStyle  # type: ignore[import-untyped]

from tools.fixture_content import (
    ACCOUNTING,
    CONSTRUCTION,
    JOB_TEXTS,
    NURSING,
    NURSING_TABLE_TERMS,
    SALES,
    SOFTWARE,
    TEACHING,
    TITLE_COMPANY,
    ContentSet,
)

ROOT = Path(__file__).resolve().parent.parent
RESUME_DIR = ROOT / "tests" / "fixtures" / "resumes"
JOB_DIR = ROOT / "tests" / "fixtures" / "jobs"

AUTHOR = "Fixture Generator"
FIXED_DATETIME = datetime(2026, 1, 1, 9, 0, 0)
FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)

PAGE_W, PAGE_H = letter
LEFT = 54.0
RIGHT = PAGE_W - 54.0
CONTENT_W = RIGHT - LEFT
BOTTOM = 54.0
LEADING = 13.0
BODY = 10.0

# Two-column PDF geometry: sidebar on the left, main column on the right.
LEFT_W = 146.0
RIGHT_X = 230.0
RIGHT_W = RIGHT - RIGHT_X

# Narrow and sparse sidebar geometry.
NARROW_SIDE_W = 86.0
NARROW_MAIN_X = 170.0
SPARSE_SIDE_W = 150.0
SPARSE_MAIN_X = 230.0

# Text box geometry (PDF): the box is narrower than the text width.
TEXTBOX_W = 380.0


# ---------------------------------------------------------------------------------------------
# PDF helpers
# ---------------------------------------------------------------------------------------------


def _canvas(path: Path, title: str) -> canvas.Canvas:
    doc = canvas.Canvas(str(path), pagesize=letter, invariant=1)
    doc.setTitle(title)
    doc.setAuthor(AUTHOR)
    doc.setCreator(AUTHOR)
    return doc


def _finish(doc: canvas.Canvas, lowest_y: float) -> None:
    if lowest_y < BOTTOM:
        raise ValueError(f"fixture content overflows one page (y={lowest_y:.1f})")
    doc.showPage()
    doc.save()


def _para(
    doc: canvas.Canvas,
    x: float,
    y: float,
    width: float,
    text: str,
    font: str = "Helvetica",
    size: float = BODY,
) -> float:
    doc.setFont(font, size)
    for line in simpleSplit(text, font, size, width):
        doc.drawString(x, y, line)
        y -= LEADING
    return y - 3


def _heading(doc: canvas.Canvas, x: float, y: float, width: float, text: str) -> float:
    doc.setFont("Helvetica-Bold", 11)
    doc.drawString(x, y, text)
    doc.line(x, y - 3, x + width, y - 3)
    return y - 20


def _header(doc: canvas.Canvas, content: ContentSet, top: float) -> float:
    doc.setFont("Helvetica-Bold", 20)
    doc.drawString(LEFT, top, content.name)
    doc.setFont("Helvetica", 9)
    doc.drawString(
        LEFT, top - 18, f"{content.email} | {content.phone} | {content.link} | {content.location}"
    )
    return top - 40


def _summary(doc: canvas.Canvas, x: float, y: float, width: float, content: ContentSet) -> float:
    y = _heading(doc, x, y, width, "Summary")
    return _para(doc, x, y, width, content.summary)


def _position_head(
    doc: canvas.Canvas,
    x: float,
    y: float,
    width: float,
    content: ContentSet,
    title: str,
    company: str,
    dates: str,
    location: str,
    flush_right: bool,
) -> float:
    head = f"{title} - {company}" if content.order == TITLE_COMPANY else f"{company} - {title}"
    doc.setFont("Helvetica-Bold", BODY)
    doc.drawString(x, y, head)
    doc.setFont("Helvetica", BODY)
    if flush_right:
        doc.drawRightString(x + width, y, dates)
        doc.drawRightString(x + width, y - LEADING, location)
    else:
        doc.drawString(x, y - LEADING, f"{dates} | {location}")
    return y - 2 * LEADING - 2


def _bullets(
    doc: canvas.Canvas, x: float, y: float, width: float, bullets: tuple[str, ...]
) -> float:
    for bullet in bullets:
        doc.setFont("Helvetica", BODY)
        doc.drawString(x, y, "•")
        for line in simpleSplit(bullet, "Helvetica", BODY, width - 12):
            doc.drawString(x + 12, y, line)
            y -= LEADING
    return y - 3


def _experience(
    doc: canvas.Canvas,
    x: float,
    y: float,
    width: float,
    content: ContentSet,
    flush_right: bool = False,
) -> float:
    y = _heading(doc, x, y, width, "Experience")
    for pos in content.positions:
        y = _position_head(
            doc,
            x,
            y,
            width,
            content,
            pos.title,
            pos.company,
            f"{pos.start} - {pos.end}",
            pos.location,
            flush_right,
        )
        y = _bullets(doc, x, y, width, pos.bullets)
    return y - 4


def _education(
    doc: canvas.Canvas,
    x: float,
    y: float,
    width: float,
    content: ContentSet,
    flush_right: bool = False,
) -> float:
    y = _heading(doc, x, y, width, "Education")
    edu = content.education
    doc.setFont("Helvetica-Bold", BODY)
    if flush_right:
        doc.drawString(x, y, edu.degree)
        doc.setFont("Helvetica", BODY)
        doc.drawRightString(x + width, y, edu.years)
        doc.drawString(x, y - LEADING, edu.institution)
        return y - 2 * LEADING - 4
    for line in simpleSplit(edu.degree, "Helvetica-Bold", BODY, width):
        doc.drawString(x, y, line)
        y -= LEADING
    doc.setFont("Helvetica", BODY)
    for line in simpleSplit(f"{edu.institution} | {edu.years}", "Helvetica", BODY, width):
        doc.drawString(x, y, line)
        y -= LEADING
    return y - 4


def _skills(doc: canvas.Canvas, x: float, y: float, width: float, content: ContentSet) -> float:
    y = _heading(doc, x, y, width, "Skills")
    return _para(doc, x, y, width, f"Skills: {', '.join(content.skills)}")


# ---------------------------------------------------------------------------------------------
# PDF renderers
# ---------------------------------------------------------------------------------------------


def render_pdf_single(path: Path, content: ContentSet) -> None:
    """Single column, full width. Order: header, summary, experience, education, skills.

    Intent: the plain case. No warnings expected.
    """
    doc = _canvas(path, f"{content.name} resume")
    y = _header(doc, content, PAGE_H - 60)
    y = _summary(doc, LEFT, y, CONTENT_W, content)
    y = _experience(doc, LEFT, y, CONTENT_W, content)
    y = _education(doc, LEFT, y, CONTENT_W, content)
    y = _skills(doc, LEFT, y, CONTENT_W, content)
    _finish(doc, y)


def render_pdf_two_column(path: Path, content: ContentSet, *, mixed: bool) -> None:
    """Full-width header; left sidebar (skills, education); right main column (summary, experience).

    Intent, mixed=False: the right column's text starts half a line pitch below the left
    column's, so a simple top-to-bottom reader does not join words of the two columns on one
    line. Expected: `two_columns`. Reading order: header, skills, education, summary, experience.

    Intent, mixed=True: both columns share identical baselines, so a simple reader joins
    left and right words into one line. Expected: `two_columns` and `merged_columns`.
    """
    doc = _canvas(path, f"{content.name} resume (two columns)")
    top = _header(doc, content, PAGE_H - 60)
    right_top = top if mixed else top - LEADING / 2
    left_y = _skills(doc, LEFT, top, LEFT_W, content)
    left_y = _education(doc, LEFT, left_y, LEFT_W, content)
    right_y = _summary(doc, RIGHT_X, right_top, RIGHT_W, content)
    right_y = _experience(doc, RIGHT_X, right_y, RIGHT_W, content)
    _finish(doc, min(left_y, right_y))


def render_pdf_table(path: Path, content: ContentSet) -> None:
    """Single column; skills shown as a plain 3x4 grid table of short single-line terms.

    Intent: a data grid with ruling lines, found by the PDF table finder. Expected: `table`.
    """
    doc = _canvas(path, f"{content.name} resume (table)")
    y = _header(doc, content, PAGE_H - 60)
    y = _summary(doc, LEFT, y, CONTENT_W, content)
    y = _experience(doc, LEFT, y, CONTENT_W, content)
    y = _education(doc, LEFT, y, CONTENT_W, content)
    y = _heading(doc, LEFT, y, CONTENT_W, "Skills")
    rows = [list(NURSING_TABLE_TERMS[i : i + 4]) for i in (0, 4, 8)]
    grid = Table(rows, colWidths=[CONTENT_W / 4] * 4, rowHeights=[18] * 3)
    grid.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ("FONT", (0, 0), (-1, -1), "Helvetica", 9),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    _, height = grid.wrapOn(doc, CONTENT_W, 200)
    grid.drawOn(doc, LEFT, y - height)
    _finish(doc, y - height)


def render_pdf_textbox(path: Path, content: ContentSet) -> None:
    """Single column; the summary sits inside a closed bordered rectangle.

    Intent: the rectangle encloses lines narrower than the text width. Expected: `text_box`.
    """
    doc = _canvas(path, f"{content.name} resume (text box)")
    y = _header(doc, content, PAGE_H - 60)
    y = _heading(doc, LEFT, y, CONTENT_W, "Summary")
    lines = simpleSplit(content.summary, "Helvetica", BODY, TEXTBOX_W - 16)
    top = y
    first = top - 14
    doc.setFont("Helvetica", BODY)
    for index, line in enumerate(lines):
        doc.drawString(LEFT + 8, first - index * LEADING, line)
    bottom = first - (len(lines) - 1) * LEADING - 10
    doc.rect(LEFT, bottom, TEXTBOX_W, top - bottom, stroke=1, fill=0)
    y = bottom - 18
    y = _experience(doc, LEFT, y, CONTENT_W, content)
    y = _education(doc, LEFT, y, CONTENT_W, content)
    y = _skills(doc, LEFT, y, CONTENT_W, content)
    _finish(doc, y)


def render_pdf_flush_right(path: Path, content: ContentSet) -> None:
    """Single column; every date and location is set flush right.

    Intent: right-aligned narrow text that must not be read as a second column. No warnings.
    """
    doc = _canvas(path, f"{content.name} resume (flush right dates)")
    y = _header(doc, content, PAGE_H - 60)
    y = _summary(doc, LEFT, y, CONTENT_W, content)
    y = _experience(doc, LEFT, y, CONTENT_W, content, flush_right=True)
    y = _education(doc, LEFT, y, CONTENT_W, content, flush_right=True)
    y = _skills(doc, LEFT, y, CONTENT_W, content)
    _finish(doc, y)


def render_pdf_sidebar(path: Path, content: ContentSet, *, sparse: bool) -> None:
    """Left sidebar holds only the skills; the main column holds summary, experience, education.

    Narrow (sparse=False): a ragged sidebar about 86 pt wide, one skill per line, about 14% of the
    page height. Sparse (sparse=True): a sidebar about 150 pt wide with three short lines, about
    5% of the page height. Both are columns and expected to give `two_columns`.
    Reading order: header, skills, summary, experience, education.
    """
    name = "narrow sidebar" if not sparse else "sparse sidebar"
    doc = _canvas(path, f"{content.name} resume ({name})")
    top = _header(doc, content, PAGE_H - 60)
    if sparse:
        side_w, main_x = SPARSE_SIDE_W, SPARSE_MAIN_X
        left_y = _heading(doc, LEFT, top, side_w, "Skills")
        groups = (content.skills[0:2], content.skills[2:4], content.skills[4:6])
        doc.setFont("Helvetica", 9)
        for index, group in enumerate(groups):
            doc.drawString(LEFT, left_y - index * 9.0, ", ".join(group))
        left_y = left_y - 2 * 9.0 - 4
    else:
        side_w, main_x = NARROW_SIDE_W, NARROW_MAIN_X
        left_y = _heading(doc, LEFT, top, side_w, "Skills")
        doc.setFont("Helvetica", 9)
        for skill in content.skills:
            doc.drawString(LEFT, left_y, skill)
            left_y -= 12.0
    main_w = RIGHT - main_x
    right_y = _summary(doc, main_x, top - LEADING / 2, main_w, content)
    right_y = _experience(doc, main_x, right_y, main_w, content)
    right_y = _education(doc, main_x, right_y, main_w, content)
    _finish(doc, min(left_y, right_y))


def render_pdf_image_only(path: Path, content: ContentSet) -> None:
    """One page holding a raster image of the text, with no text layer.

    Intent: no characters can be extracted. Expected status: `no_text_layer`.
    """
    scale = 150 / 72
    image = Image.new("RGB", (round(PAGE_W * scale), round(PAGE_H * scale)), "white")
    draw = ImageDraw.Draw(image)
    heading_font = ImageFont.load_default(size=44)
    body_font = ImageFont.load_default(size=30)
    lines: list[tuple[str, ImageFont.FreeTypeFont | ImageFont.ImageFont]] = [
        (content.name, heading_font),
        (f"{content.email} | {content.phone} | {content.location}", body_font),
        ("Summary", heading_font),
    ]
    lines += [(line, body_font) for line in textwrap.wrap(content.summary, 80)]
    y = 140
    for text, font in lines:
        draw.text((140, y), text, fill="black", font=font)
        y += 60
    doc = _canvas(path, f"{content.name} scan")
    doc.drawImage(ImageReader(image), 0, 0, width=PAGE_W, height=PAGE_H)
    doc.showPage()
    doc.save()


# ---------------------------------------------------------------------------------------------
# DOCX helpers
# ---------------------------------------------------------------------------------------------


def _docx_new(content: ContentSet, title: str) -> DocxDocument:
    doc = new_docx()
    props = doc.core_properties
    props.author = AUTHOR
    props.last_modified_by = AUTHOR
    props.title = title
    props.subject = ""
    props.keywords = ""
    props.comments = ""
    props.created = FIXED_DATETIME
    props.modified = FIXED_DATETIME
    props.revision = 1
    doc.add_paragraph(content.name, style="Title")
    doc.add_paragraph(f"{content.email} | {content.phone} | {content.link} | {content.location}")
    return doc


def _d_summary(doc: DocxDocument, content: ContentSet) -> None:
    doc.add_paragraph("Summary", style="Heading 1")
    doc.add_paragraph(content.summary)


def _d_experience(doc: DocxDocument, content: ContentSet) -> None:
    doc.add_paragraph("Experience", style="Heading 1")
    for pos in content.positions:
        if content.order == TITLE_COMPANY:
            head = f"{pos.title} - {pos.company}"
        else:
            head = f"{pos.company} - {pos.title}"
        paragraph = doc.add_paragraph()
        paragraph.add_run(head).bold = True
        doc.add_paragraph(f"{pos.start} - {pos.end} | {pos.location}")
        for bullet in pos.bullets:
            doc.add_paragraph(bullet, style="List Bullet")


def _d_education(doc: DocxDocument, content: ContentSet) -> None:
    doc.add_paragraph("Education", style="Heading 1")
    edu = content.education
    doc.add_paragraph().add_run(edu.degree).bold = True
    doc.add_paragraph(f"{edu.institution} | {edu.years}")


def _d_skills(doc: DocxDocument, content: ContentSet) -> None:
    doc.add_paragraph("Skills", style="Heading 1")
    doc.add_paragraph(f"Skills: {', '.join(content.skills)}")


def _save_docx(doc: DocxDocument, path: Path) -> None:
    buffer = io.BytesIO()
    doc.save(buffer)
    source = zipfile.ZipFile(io.BytesIO(buffer.getvalue()))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            entry = zipfile.ZipInfo(info.filename, date_time=FIXED_ZIP_TIME)
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o600 << 16
            target.writestr(entry, source.read(info.filename))


# ---------------------------------------------------------------------------------------------
# DOCX renderers
# ---------------------------------------------------------------------------------------------


def render_docx_single(path: Path, content: ContentSet) -> None:
    """Single column. Order: header, summary, experience, education, skills. No warnings."""
    doc = _docx_new(content, f"{content.name} resume")
    _d_summary(doc, content)
    _d_experience(doc, content)
    _d_education(doc, content)
    _d_skills(doc, content)
    _save_docx(doc, path)


def render_docx_two_column(path: Path, content: ContentSet) -> None:
    """Section with two columns (`w:cols num="2"`).

    Intent: the sidebar text (header, skills, education) comes first in document order, then a
    column break, then summary and experience. Expected: `two_columns`, and reading order
    header, skills, education, summary, experience.
    """
    doc = _docx_new(content, f"{content.name} resume (two columns)")
    section = doc.sections[0]
    sect_pr = section._sectPr
    cols = sect_pr.find(qn("w:cols"))
    if cols is None:
        cols = parse_xml(
            '<w:cols xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>'
        )
        sect_pr.append(cols)
    cols.set(qn("w:num"), "2")
    cols.set(qn("w:space"), "720")
    _d_skills(doc, content)
    _d_education(doc, content)
    doc.add_paragraph().add_run().add_break(WD_BREAK.COLUMN)
    _d_summary(doc, content)
    _d_experience(doc, content)
    _save_docx(doc, path)


def render_docx_table(path: Path, content: ContentSet) -> None:
    """Single column; skills as a 3x4 data table with single-line cells.

    Intent: a data table, not a layout table. Expected: `table`.
    """
    doc = _docx_new(content, f"{content.name} resume (table)")
    _d_summary(doc, content)
    _d_experience(doc, content)
    _d_education(doc, content)
    doc.add_paragraph("Skills", style="Heading 1")
    table = doc.add_table(rows=3, cols=4)
    table.style = doc.styles["Table Grid"]
    for index, term in enumerate(NURSING_TABLE_TERMS):
        table.cell(index // 4, index % 4).text = term
    _save_docx(doc, path)


_VML_TEXTBOX = (
    '<w:r xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:v="urn:schemas-microsoft-com:vml" '
    'xmlns:o="urn:schemas-microsoft-com:office:office">'
    "<w:pict>"
    '<v:shape id="SummaryBox" o:spid="_x0000_s1026" type="#_x0000_t202" '
    'style="position:relative;width:380pt;height:96pt;z-index:1" filled="f" stroked="t">'
    '<v:textbox><w:txbxContent><w:p><w:r><w:t xml:space="preserve">{text}</w:t></w:r></w:p>'
    "</w:txbxContent></v:textbox>"
    "</v:shape>"
    "</w:pict>"
    "</w:r>"
)


def render_docx_textbox(path: Path, content: ContentSet) -> None:
    """Single column; the summary text sits inside a bordered text box (`w:txbxContent`).

    Intent: the box content is part of the text stream. Expected: `text_box`.
    """
    doc = _docx_new(content, f"{content.name} resume (text box)")
    doc.add_paragraph("Summary", style="Heading 1")
    paragraph = doc.add_paragraph()
    paragraph._p.append(parse_xml(_VML_TEXTBOX.format(text=escape(content.summary))))
    _d_experience(doc, content)
    _d_education(doc, content)
    _d_skills(doc, content)
    _save_docx(doc, path)


# ---------------------------------------------------------------------------------------------
# Plan and entry point
# ---------------------------------------------------------------------------------------------

PlanEntry = tuple[str, Callable[[Path], None]]


def _plan() -> list[PlanEntry]:
    plan: list[PlanEntry] = [
        ("nursing_single.pdf", lambda p: render_pdf_single(p, NURSING)),
        ("nursing_single.docx", lambda p: render_docx_single(p, NURSING)),
        ("nursing_two_col.pdf", lambda p: render_pdf_two_column(p, NURSING, mixed=False)),
        ("nursing_two_col.docx", lambda p: render_docx_two_column(p, NURSING)),
        ("nursing_two_col_mixed.pdf", lambda p: render_pdf_two_column(p, NURSING, mixed=True)),
        ("nursing_table.pdf", lambda p: render_pdf_table(p, NURSING)),
        ("nursing_table.docx", lambda p: render_docx_table(p, NURSING)),
        ("nursing_textbox.pdf", lambda p: render_pdf_textbox(p, NURSING)),
        ("nursing_textbox.docx", lambda p: render_docx_textbox(p, NURSING)),
        ("image_only.pdf", lambda p: render_pdf_image_only(p, NURSING)),
        ("detect_flush_right_dates.pdf", lambda p: render_pdf_flush_right(p, NURSING)),
        ("detect_narrow_sidebar.pdf", lambda p: render_pdf_sidebar(p, NURSING, sparse=False)),
        ("detect_sparse_sidebar.pdf", lambda p: render_pdf_sidebar(p, NURSING, sparse=True)),
    ]
    for content in (ACCOUNTING, CONSTRUCTION, TEACHING, SALES, SOFTWARE):
        plan.append((f"{content.field}_single.pdf", _pdf_single(content)))
        plan.append((f"{content.field}_single.docx", _docx_single(content)))
    return plan


def _pdf_single(content: ContentSet) -> Callable[[Path], None]:
    return lambda p: render_pdf_single(p, content)


def _docx_single(content: ContentSet) -> Callable[[Path], None]:
    return lambda p: render_docx_single(p, content)


def main() -> int:
    RESUME_DIR.mkdir(parents=True, exist_ok=True)
    JOB_DIR.mkdir(parents=True, exist_ok=True)
    for filename, render in _plan():
        target = RESUME_DIR / filename
        render(target)
        print(f"wrote {target.relative_to(ROOT)}")
    for field, text in JOB_TEXTS.items():
        target = JOB_DIR / f"{field}.txt"
        target.write_text(text + "\n", encoding="utf-8", newline="\n")
        print(f"wrote {target.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
