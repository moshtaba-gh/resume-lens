"""The read and layout sections of rules.toml exist with the right types."""

from __future__ import annotations

import re
from typing import Any

from resume_lens import rules


def _section(*path: str) -> dict[str, Any]:
    node: Any = rules.load_rules()
    for key in path:
        node = node[key]
    assert isinstance(node, dict)
    return node


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _str_list(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def test_report_section_is_kept() -> None:
    assert isinstance(_section("report")["method_note"], str)


def test_read_section_numbers() -> None:
    read = _section("read")
    for key in ("sniff_bytes", "max_bytes", "max_pages", "min_text_chars"):
        assert isinstance(read[key], int), key
    for key in ("pdf_x_tolerance", "pdf_y_tolerance"):
        assert _is_number(read[key]), key
    assert _str_list(read["bold_font_markers"])


def test_read_docx_section() -> None:
    docx = _section("read", "docx")
    for key in (
        "max_uncompressed_bytes",
        "layout_table_min_rich_cells",
        "layout_table_min_cell_paragraphs",
        "layout_table_min_cell_chars",
    ):
        assert isinstance(docx[key], int), key


def test_read_text_box_section() -> None:
    box = _section("read", "text_box")
    for key in ("max_line_width_share", "max_area_share", "min_width", "min_height", "tolerance"):
        assert _is_number(box[key]), key


def test_language_section() -> None:
    language = _section("language")
    assert isinstance(language["min_tokens"], int)
    for key in ("min_latin_share", "min_stopword_ratio"):
        assert _is_number(language[key]), key
    assert _str_list(language["stopwords"])
    assert len(language["stopwords"]) > 0


def test_layout_section() -> None:
    layout = _section("layout")
    for key in ("line_center_tolerance", "segment_gap_factor", "epsilon", "excerpt_chars"):
        assert _is_number(layout[key]), key
    assert _str_list(layout["marker_glyphs"])
    assert _str_list(layout["bullet_style_prefixes"])
    assert isinstance(layout["default_marker"], str)
    assert isinstance(layout["excerpt_lines"], int)
    pattern = layout["marker_cid_pattern"]
    assert isinstance(pattern, str)
    re.compile(pattern)


def test_layout_columns_section() -> None:
    columns = _section("layout", "columns")
    for key in (
        "scan_start_pct",
        "scan_end_pct",
        "scan_step_pct",
        "min_boxes_per_side",
    ):
        assert isinstance(columns[key], int), key
    assert columns["scan_step_pct"] > 0
    for key in (
        "min_height_share",
        "flush_right_tolerance",
        "flush_right_share",
        "flush_right_max_width_share",
        "merged_min_mixed_share",
    ):
        assert _is_number(columns[key]), key


def test_sections_tables() -> None:
    sections = _section("sections")
    for key in ("max_heading_words", "max_joined_parts"):
        assert isinstance(sections[key], int) and sections[key] >= 1, key
    assert isinstance(sections["strip_chars"], str)
    for key in ("joiners", "reject_final_chars"):
        assert _str_list(sections[key]) and sections[key], key

    kinds = _section("sections", "kinds")
    allowed = {
        "summary",
        "experience",
        "education",
        "skills",
        "projects",
        "certifications",
        "other",
    }
    assert set(kinds) <= allowed
    assert {"summary", "experience", "education", "skills"} <= set(kinds)

    seen: set[str] = set()
    for kind, phrases in kinds.items():
        assert _str_list(phrases) and phrases, kind
        for phrase in phrases:
            assert phrase == phrase.casefold() and "  " not in phrase, phrase
            assert phrase == " ".join(phrase.split()), phrase
            assert not any(symbol in phrase for symbol in ("&", "/", "+", ",")), phrase
            assert phrase not in seen, f"duplicate phrase: {phrase}"
            seen.add(phrase)
