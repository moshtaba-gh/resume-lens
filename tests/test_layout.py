"""layout.layout on hand-built Documents: grouping, markers, columns, warnings and DOCX paths."""

from __future__ import annotations

import pytest

from resume_lens.layout import layout
from resume_lens.model import BBox, Document, LayoutResult, Paragraph, Region, Word

PAGE = (612.0, 792.0)

# A spec for one PDF row: (page, x0, top, texts, size). Words are spaced 5 pt apart.
Row = tuple[int, float, float, list[str], float]


def _pdf(rows: list[Row], page_count: int = 1) -> Document:
    words: list[Word] = []
    for page, x0, top, texts, size in rows:
        x = x0
        for text in texts:
            width = len(text) * size * 0.5
            words.append(
                Word(
                    id=len(words),
                    text=text,
                    page=page,
                    bbox=BBox(x, top, x + width, top + size),
                    font_name="Helvetica",
                    size=size,
                    bold=False,
                )
            )
            x += width + 5
    return Document(
        source_format="pdf",
        page_count=page_count,
        words=tuple(words),
        page_sizes=tuple(PAGE for _ in range(page_count)),
    )


def _texts(result: LayoutResult) -> list[str]:
    return [line.text for line in result.lines]


def _codes(result: LayoutResult) -> list[str]:
    return [w.code for w in result.warnings]


# --- rows, lines and markers -------------------------------------------------------------------


def test_bullet_in_smaller_box_offset_by_a_point_stays_in_its_row() -> None:
    bullet = Word(0, "•", 1, BBox(72, 101, 78, 107), "Symbol", 6.0, False)
    text = Word(1, "Managed", 1, BBox(84, 100, 130, 110), "Helvetica", 10.0, False)
    result = layout(Document("pdf", 1, words=(bullet, text), page_sizes=(PAGE,)))
    assert len(result.lines) == 1
    line = result.lines[0]
    assert line.text == "Managed"
    assert line.marker == "•"


def test_cid_glyph_gives_default_marker() -> None:
    result = layout(_pdf([(1, 72, 100, ["(cid:127)", "Managed", "teams"], 10.0)]))
    assert result.lines[0].marker == "•"
    assert result.lines[0].text == "Managed teams"


def test_row_of_only_a_glyph_is_dropped() -> None:
    result = layout(_pdf([(1, 72, 100, ["•"], 10.0), (1, 72, 130, ["Summary"], 10.0)]))
    assert _texts(result) == ["Summary"]
    assert result.lines[0].index == 0


def test_rows_thirteen_points_apart_stay_separate() -> None:
    result = layout(_pdf([(1, 72, 100, ["First"], 10.0), (1, 72, 113, ["Second"], 10.0)]))
    assert _texts(result) == ["First", "Second"]


def test_nine_point_rows_nine_points_apart_stay_separate() -> None:
    result = layout(_pdf([(1, 72, 100, ["First"], 9.0), (1, 72, 109, ["Second"], 9.0)]))
    assert _texts(result) == ["First", "Second"]


def test_line_index_is_contiguous_across_pages_and_pages_are_right() -> None:
    rows: list[Row] = [
        (1, 72, 100, ["Page", "one"], 10.0),
        (1, 72, 130, ["Second", "line"], 10.0),
        (2, 72, 100, ["Page", "two"], 10.0),
    ]
    result = layout(_pdf(rows, page_count=2))
    assert [line.index for line in result.lines] == [0, 1, 2]
    assert [line.page for line in result.lines] == [1, 1, 2]
    assert all("\n" not in line.text for line in result.lines)
    assert all(line.text and line.text == line.text.strip() for line in result.lines)


# --- columns -------------------------------------------------------------------------------------

LEFT_ROWS = ["Skills here", "Second skill", "Third skill", "Fourth skill", "Fifth skill"]
RIGHT_ROWS = [
    "Work item with a longer description",
    "Short",
    "A medium length item of work",
    "Tiny",
    "Another substantial piece of experience text",
]


def _two_column(
    header_top: float = 60.0,
    right_offset: float = 0.0,
    right_x0: float = 340.0,
    right_rows: list[str] = RIGHT_ROWS,
    left_rows: list[str] = LEFT_ROWS,
) -> list[Row]:
    rows: list[Row] = [(1, 72, header_top, ["Full width header line"], 12.0)]
    for index, text in enumerate(left_rows):
        rows.append((1, 72, 120 + index * 20, [text], 10.0))
    for index, text in enumerate(right_rows):
        rows.append((1, right_x0, 120 + index * 20 + right_offset, [text], 10.0))
    return rows


def test_aligned_two_columns_give_two_columns_and_merged_columns() -> None:
    result = layout(_pdf(_two_column()))
    assert _codes(result) == ["two_columns", "merged_columns"]
    texts = _texts(result)
    assert texts[0] == "Full width header line"
    assert texts.index("Skills here") < texts.index("Work item with a longer description")


def test_left_column_lines_come_before_right_column_lines() -> None:
    texts = _texts(layout(_pdf(_two_column(right_offset=10.0))))
    assert texts[0] == "Full width header line"
    left_positions = [texts.index(item) for item in LEFT_ROWS]
    right_positions = [texts.index(item) for item in RIGHT_ROWS]
    assert left_positions == sorted(left_positions)
    assert max(left_positions) < min(right_positions)


def test_half_line_offset_columns_give_two_columns_only() -> None:
    result = layout(_pdf(_two_column(right_offset=10.0)))
    assert _codes(result) == ["two_columns"]


def test_flush_right_date_boxes_are_not_a_column() -> None:
    rows: list[Row] = [(1, 72, 60, ["Title line for the page"], 12.0)]
    for index, text in enumerate(["Engineer", "Analyst", "Clerk", "Intern", "Lead"]):
        rows.append((1, 72, 120 + index * 20, [text], 10.0))
    for index, width_text in enumerate(["2019", "2020", "2021"]):
        # Narrow boxes that all end at the same right edge (x1 = 540).
        x0 = 540 - len(width_text) * 5.0
        rows.append((1, x0, 120 + index * 20, [width_text], 10.0))
    assert "two_columns" not in _codes(layout(_pdf(rows)))


def test_ragged_right_edges_give_two_columns() -> None:
    rows: list[Row] = [(1, 72, 60, ["Title line for the page"], 12.0)]
    for index, text in enumerate(["Engineer", "Analyst", "Clerk", "Intern", "Lead"]):
        rows.append((1, 72, 120 + index * 20, [text], 10.0))
    rows.append((1, 340, 120, ["Wide box with a long run of words"], 10.0))
    rows.append((1, 400, 140, ["Mid"], 10.0))
    rows.append((1, 470, 160, ["Pm"], 10.0))
    assert "two_columns" in _codes(layout(_pdf(rows)))


def test_left_side_of_two_boxes_gives_no_columns() -> None:
    rows: list[Row] = [
        (1, 72, 120, ["Only one"], 10.0),
        (1, 72, 140, ["Only two"], 10.0),
    ]
    for index, text in enumerate(RIGHT_ROWS):
        rows.append((1, 340, 120 + index * 20, [text], 10.0))
    assert "two_columns" not in _codes(layout(_pdf(rows)))


def test_left_side_under_five_percent_of_height_gives_no_columns() -> None:
    # Five left boxes stacked within 40 pt (about 5% of 792) at the top of the page.
    rows: list[Row] = []
    for index, text in enumerate(["Alpha", "Beta", "Gamma"]):
        rows.append((1, 72, 100 + index * 10, [text], 6.0))
    for index, text in enumerate(RIGHT_ROWS):
        rows.append((1, 340, 100 + index * 10, [text], 6.0))
    assert "two_columns" not in _codes(layout(_pdf(rows)))


def test_single_column_gives_no_columns() -> None:
    rows: list[Row] = [
        (1, 72, 120 + index * 20, [text], 10.0) for index, text in enumerate(LEFT_ROWS + RIGHT_ROWS)
    ]
    assert _codes(layout(_pdf(rows))) == []


def test_columns_only_on_page_two_warn_with_page_two() -> None:
    rows: list[Row] = [(1, 72, 120, ["Single page one text"], 10.0)]
    rows += [(2, x0, top, texts, size) for _, x0, top, texts, size in _two_column()]
    result = layout(_pdf(rows, page_count=2))
    two = [w for w in result.warnings if w.code == "two_columns"]
    assert len(two) == 1
    assert two[0].page == 2


# --- DOCX path -----------------------------------------------------------------------------------


def _docx(paragraphs: list[Paragraph], regions: tuple[Region, ...] = ()) -> Document:
    return Document("docx", page_count=1, paragraphs=tuple(paragraphs), regions=regions)


def test_docx_newline_gives_two_lines() -> None:
    result = layout(_docx([Paragraph(0, "Jordan Example\nRiverton", 1)]))
    assert _texts(result) == ["Jordan Example", "Riverton"]
    assert all(line.bbox is None for line in result.lines)


def test_docx_list_bullet_style_gives_default_marker() -> None:
    result = layout(_docx([Paragraph(0, "Managed a team", 1, style="ListBullet")]))
    assert result.lines[0].marker == "•"
    assert result.lines[0].text == "Managed a team"


def test_docx_columns_and_layout_table_give_two_columns_never_table() -> None:
    paragraphs = [Paragraph(0, "Skills in the left column", 1), Paragraph(1, "Education", 1)]
    for kind in ("columns", "layout_table"):
        result = layout(_docx(paragraphs, (Region(kind, 1, (0, 1)),)))
        assert _codes(result) == ["two_columns"]


def test_docx_table_region_gives_table_with_excerpt() -> None:
    paragraphs = [Paragraph(0, "Cell one", 1), Paragraph(1, "Cell two", 1)]
    result = layout(_docx(paragraphs, (Region("table", 1, (0, 1)),)))
    assert _codes(result) == ["table"]
    assert result.warnings[0].excerpt == "Cell one | Cell two"
    assert result.warnings[0].page == 1


def test_warning_order_follows_page_then_rank() -> None:
    doc = Document(
        "docx",
        page_count=2,
        paragraphs=(
            Paragraph(0, "Text on page one", 1),
            Paragraph(1, "Text on page two", 2),
        ),
        regions=(
            Region("text_box", 2, (1,)),
            Region("table", 1, (0,)),
            Region("columns", 2, (1,)),
        ),
    )
    result = layout(doc)
    assert [(w.page, w.code) for w in result.warnings] == [
        (1, "table"),
        (2, "two_columns"),
        (2, "text_box"),
    ]


def test_unknown_source_format_raises_value_error() -> None:
    with pytest.raises(ValueError):
        layout(Document("rtf", 1))


def test_docx_default_bullet_goes_on_first_non_empty_part() -> None:
    result = layout(_docx([Paragraph(0, "\n\nManaged a team", 1, style="ListBullet")]))
    assert _texts(result) == ["Managed a team"]
    assert result.lines[0].marker == "•"
